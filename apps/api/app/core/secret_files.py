import os
import stat
from pathlib import Path

from sqlalchemy import URL

MAX_SECRET_BYTES = 4096
PRODUCTION_SECRET_ROOT = Path("/run/secrets")


class SecretFileError(ValueError):
    """A safe configuration error that names only the affected variable."""


def read_secret_file(
    variable_name: str,
    path_value: str | None,
    *,
    required: bool = True,
    maximum_bytes: int = MAX_SECRET_BYTES,
) -> str | None:
    if path_value is None or not path_value.strip():
        if required:
            raise SecretFileError(f"{variable_name} is required")
        return None
    path = Path(path_value)
    try:
        metadata = os.lstat(path)
    except OSError as exc:
        raise SecretFileError(f"{variable_name} is unavailable") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise SecretFileError(f"{variable_name} must reference a regular file")
    if metadata.st_size > maximum_bytes:
        raise SecretFileError(f"{variable_name} exceeds the size limit")
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise SecretFileError(f"{variable_name} is unreadable") from exc
    if len(payload) > maximum_bytes:
        raise SecretFileError(f"{variable_name} exceeds the size limit")
    if b"\x00" in payload:
        raise SecretFileError(f"{variable_name} contains invalid data")
    try:
        value = payload.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise SecretFileError(f"{variable_name} contains invalid data") from exc
    if required and not value:
        raise SecretFileError(f"{variable_name} is empty")
    return value or None


def require_production_secret_path(variable_name: str, path_value: str | None) -> str:
    expected = PRODUCTION_SECRET_ROOT / variable_name.removesuffix("_FILE").casefold()
    if path_value != str(expected):
        raise SecretFileError(f"{variable_name} must use the fixed production path")
    return str(expected)


def build_postgres_url(
    *,
    host: str,
    port: int,
    database: str,
    user: str,
    password: str,
) -> str:
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
    ).render_as_string(hide_password=False)
