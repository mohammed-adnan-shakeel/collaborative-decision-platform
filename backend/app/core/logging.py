import json
import logging
import sys
from datetime import datetime, timezone

from app.core.correlation import get_correlation_id

SENSITIVE_KEYS = frozenset({
    "password", "password_hash", "otp", "token", "access_token",
    "refresh_token", "refresh_token_hash", "token_hash", "secret",
    "client_secret", "authorization", "cookie", "set-cookie",
    "pepper", "jwt_secret",
})


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: ("***" if k.lower() in SENSITIVE_KEYS else _scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    return obj


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": get_correlation_id(),
        }
        # Include extra fields but scrub them
        extra = {
            k: v for k, v in record.__dict__.items()
            if not k.startswith("_") and k not in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "message",
                "asctime", "taskName",
            }
        }
        if extra:
            payload["extra"] = _scrub(extra)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: str) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())