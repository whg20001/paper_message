from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def local_feed_date(value: datetime, timezone_name: str) -> date:
    if value.tzinfo is None:
        raise ValueError("Feed instant must be timezone-aware")
    try:
        timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Timezone must be a valid IANA name") from exc
    return value.astimezone(timezone).date()
