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
_MAILTO_PATTERN = re.compile(r"(?i)(mailto(?:=|:|%3d|%3a))([^&\s\"']+)")
_EMAIL_PATTERN = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
_SENSITIVE_DEPENDENCY_LOGGERS = ("httpx", "httpcore")


def redact(value: str) -> str:
    value = _URL_PASSWORD_PATTERN.sub(r"\1***\3", value)
    value = _MAILTO_PATTERN.sub(r"\1***", value)
    value = _EMAIL_PATTERN.sub("***@***", value)
    return _SECRET_PATTERN.sub(r"\1\2***", value)


def suppress_sensitive_dependency_request_logs() -> None:
    for logger_name in _SENSITIVE_DEPENDENCY_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.WARNING)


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
    suppress_sensitive_dependency_request_logs()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
