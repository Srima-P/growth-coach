import os
from datetime import date, datetime

from .config import TZ


def now() -> datetime:
    """Current local time. Set COACH_NOW=2026-12-25T09:00 to simulate."""
    fake = os.getenv("COACH_NOW")
    return datetime.fromisoformat(fake).replace(tzinfo=TZ) if fake else datetime.now(TZ)


def today() -> date:
    return now().date()
