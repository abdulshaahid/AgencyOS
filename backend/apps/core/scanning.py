"""Virus scanning through clamd's INSTREAM protocol (no extra dependency). Configure with CLAMAV_HOST."""

import logging
import socket
import struct

from django.conf import settings

log = logging.getLogger(__name__)
CHUNK = 64 * 1024


class ScanResult:
    def __init__(self, status: str, detail: str = ""):
        self.status, self.detail = status, detail


def scan_file(fileobj) -> ScanResult:
    from .models import Attachment

    host = settings.UPLOADS["CLAMAV_HOST"]
    if not host:
        return ScanResult(Attachment.Scan.SKIPPED, "No scanner configured")
    try:
        with socket.create_connection((host, settings.UPLOADS["CLAMAV_PORT"]), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            fileobj.seek(0)
            while chunk := fileobj.read(CHUNK):
                sock.sendall(struct.pack("!L", len(chunk)) + chunk)
            sock.sendall(struct.pack("!L", 0))
            reply = sock.recv(4096).decode(errors="replace").strip("\0 \n")
    except OSError as exc:
        log.warning("clamd unreachable: %s", exc)
        return ScanResult(Attachment.Scan.ERROR, "Scanner unavailable")
    if reply.endswith("OK"):
        return ScanResult(Attachment.Scan.CLEAN)
    if "FOUND" in reply:
        return ScanResult(Attachment.Scan.INFECTED, reply.split(":", 1)[-1].replace("FOUND", "").strip()[:255])
    return ScanResult(Attachment.Scan.ERROR, reply[:255])
