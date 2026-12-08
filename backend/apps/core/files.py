"""Upload validation and signed, expiring download URLs."""

import hashlib
import mimetypes
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.core.files.storage import default_storage
from rest_framework.exceptions import ValidationError

from .models import Attachment

SALT = "fb360.file-download"

# Leading bytes of formats that are commonly disguised; a mismatch with the extension is rejected.
_MAGIC = {
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG"],
    "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"],
    "gif": [b"GIF8"],
    "zip": [b"PK\x03\x04", b"PK\x05\x06"],
    "docx": [b"PK\x03\x04"], "xlsx": [b"PK\x03\x04"], "pptx": [b"PK\x03\x04"],
}
_BLOCKED_PREFIXES = [b"MZ", b"\x7fELF", b"#!"]


def validate_upload(upload) -> str:
    cfg = settings.UPLOADS
    ext = Path(upload.name).suffix.lower().lstrip(".")
    if ext not in cfg["ALLOWED_EXTENSIONS"]:
        raise ValidationError({"file": f".{ext or '?'} files aren't allowed. Allowed: {', '.join(cfg['ALLOWED_EXTENSIONS'])}."})
    if upload.size > cfg["MAX_MB"] * 1024 * 1024:
        raise ValidationError({"file": f"Files can be at most {cfg['MAX_MB']} MB."})
    if upload.size == 0:
        raise ValidationError({"file": "The file is empty."})
    head = upload.read(16)
    upload.seek(0)
    if any(head.startswith(p) for p in _BLOCKED_PREFIXES):
        raise ValidationError({"file": "Executable files aren't allowed."})
    if ext in _MAGIC and not any(head.startswith(m) for m in _MAGIC[ext]):
        raise ValidationError({"file": f"This file's contents don't match the .{ext} extension."})
    return ext


def sha256_of(upload) -> str:
    h = hashlib.sha256()
    for chunk in upload.chunks():
        h.update(chunk)
    upload.seek(0)
    return h.hexdigest()


def guess_mime(name: str) -> str:
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def is_downloadable(att: Attachment) -> bool:
    if att.scan_status == Attachment.Scan.INFECTED:
        return False
    if settings.UPLOADS["SCAN_REQUIRED"]:
        return att.scan_status == Attachment.Scan.CLEAN
    return att.scan_status != Attachment.Scan.PENDING or not settings.UPLOADS["CLAMAV_HOST"]


def signed_url(att: Attachment) -> str:
    """A short-lived URL. S3 storage presigns natively; local storage uses a signed token route."""
    ttl = settings.UPLOADS["URL_TTL_SECONDS"]
    if settings.S3_BUCKET and settings.UPLOADS["PRESIGNED_DOWNLOADS"]:
        return default_storage.url(att.file.name, parameters={
            "ResponseContentDisposition": f'attachment; filename="{att.name}"'}, expire=ttl)
    token = signing.dumps({"a": att.pk}, salt=SALT, compress=True)
    return f"/api/files/{token}"


def unsign(token: str) -> int | None:
    try:
        return signing.loads(token, salt=SALT, max_age=settings.UPLOADS["URL_TTL_SECONDS"])["a"]
    except (signing.BadSignature, KeyError, TypeError):
        return None
