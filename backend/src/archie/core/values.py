"""JSON forms of Archie's Layer 12 values (shared by literals and the run
boundary; the generated runtime has its own copy of the same rules).

    Date      "2026-12-20"
    DateTime  "2026-12-20T14:30:00Z"   always UTC
    Duration  "P1DT2H30M"              ISO 8601: days, hours, minutes, seconds
    Decimal   "12.50"                  a string, so values stay exact
"""

import re
from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import timedelta
from decimal import Decimal
from decimal import InvalidOperation

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]00:00)$"
)
_DURATION = re.compile(
    r"^(-)?P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d{1,6})?)S)?)?$"
)
_DECIMAL = re.compile(r"^-?\d+(\.\d+)?$")


def parse_date(text: str) -> date:
    if not _DATE.fullmatch(text):
        raise ValueError("expected a date such as 2026-12-20")
    return date.fromisoformat(text)


def parse_datetime(text: str) -> datetime:
    if not _DATETIME.fullmatch(text):
        raise ValueError("expected a UTC date and time such as 2026-12-20T14:30:00Z")
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def format_datetime(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_duration(text: str) -> timedelta:
    match = _DURATION.fullmatch(text)
    if not match or text.rstrip("-") in ("P", "PT") or text.endswith("T"):
        raise ValueError("expected an ISO 8601 duration such as PT1H30M or P2D")
    sign, days, hours, minutes, seconds = match.groups()
    if not any((days, hours, minutes, seconds)):
        raise ValueError("expected an ISO 8601 duration such as PT1H30M or P2D")
    value = timedelta(
        days=int(days or 0),
        hours=int(hours or 0),
        minutes=int(minutes or 0),
        seconds=float(seconds or 0),
    )
    return -value if sign else value


def format_duration(value: timedelta) -> str:
    if value < timedelta(0):
        return "-" + format_duration(-value)
    days, seconds, micros = value.days, value.seconds, value.microseconds
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    time = ""
    if hours:
        time += f"{hours}H"
    if minutes:
        time += f"{minutes}M"
    if secs or micros:
        time += (f"{secs}.{micros:06d}".rstrip("0") if micros else str(secs)) + "S"
    if not days and not time:
        return "PT0S"
    return "P" + (f"{days}D" if days else "") + (f"T{time}" if time else "")


def parse_decimal(text: str) -> Decimal:
    if not _DECIMAL.fullmatch(text.strip()):
        raise ValueError("expected a decimal number such as 12.50")
    try:
        return Decimal(text.strip())
    except InvalidOperation:
        raise ValueError("expected a decimal number such as 12.50") from None
