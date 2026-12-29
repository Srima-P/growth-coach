"""Pure streak and statistics logic. No I/O."""
from dataclasses import dataclass

FREEZES_PER_MONTH = 2


@dataclass
class Streak:
    current: int = 0
    best: int = 0
    freezes_left: int = FREEZES_PER_MONTH
    unverified: int = 0


def compute(runs, month: str) -> Streak:
    """runs: (iso_date, status) pairs for one task. month: 'YYYY-MM' of today.

    Only scheduled days have runs, so rest days never break a streak.
    pending and unverified are neutral until resolved. A freeze is used only
    when there is a streak to protect.
    """
    s, used = Streak(), {}
    for day, status in sorted(runs):
        m = day[:7]
        if status == "done":
            s.current += 1
            s.best = max(s.best, s.current)
        elif status == "unverified":
            s.unverified += 1
        elif status in ("skipped", "missed") and s.current:
            if used.get(m, 0) < FREEZES_PER_MONTH:
                used[m] = used.get(m, 0) + 1
            else:
                s.current = 0
    s.freezes_left = FREEZES_PER_MONTH - used.get(month, 0)
    return s


def completion_rate(statuses):
    """done / resolved, or None when nothing is resolved."""
    resolved = [x for x in statuses if x in ("done", "skipped", "missed")]
    return resolved.count("done") / len(resolved) if resolved else None
