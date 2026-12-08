"""Structured logging helpers (``LOG_FORMAT=json``)."""

import json
import logging
from datetime import UTC, datetime

from . import context


class RequestContextFilter(logging.Filter):
    def filter(self, record):
        ctx = context.current()
        record.request_id = ctx.request_id if ctx else "-"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
