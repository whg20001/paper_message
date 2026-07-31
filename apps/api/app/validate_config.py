import sys

from pydantic import ValidationError

from app.core.config import Settings


def main() -> int:
    try:
        Settings()
    except ValidationError as error:
        missing_fields = sorted(
            str(item["loc"][0]).upper()
            for item in error.errors(include_input=False, include_url=False)
            if item["type"] == "missing" and item["loc"]
        )
        if missing_fields:
            print(
                "Configuration error: missing required variables: " + ", ".join(missing_fields),
                file=sys.stderr,
            )
        else:
            print("Configuration error: one or more values are invalid", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
