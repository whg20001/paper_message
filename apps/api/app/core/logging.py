import contextvars
import json
import logging
import re
from datetime import UTC, datetime

request_id_context: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SECRET_PATTERN = re.compile(
    r"(?i)(password|token|authorization|cookie|api[_-]?key)([\s='\":]+)([^\s,;}]+)"
)
_URL_PASSWORD_PATTERN = re.compile(r"(://[^:/\s]+:)([^@/\s]+)(@)")


def redact(value: str) -> str:
    value = _URL_PASSWORD_PATTERN.sub(r"\1***\3", value)
    return _SECRET_PATTERN.sub(r"\1\2***", value)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
            "request_id": request_id_context.get(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
