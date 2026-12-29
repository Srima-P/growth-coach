"""Statistics computed by code from task_runs."""
from datetime import date, timedelta

from . import streaks, tasks

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def week(db, user_id, end: date) -> dict:
    tasks.sync(db, user_id)
    start = end - timedelta(6)
    rows = db.execute(
        "SELECT r.date, r.status, t.title FROM task_runs r JOIN tasks t ON t.id=r.task_id "
        "WHERE r.user_id=? AND r.date BETWEEN ? AND ?",
        (user_id, start.isoformat(), end.isoformat())).fetchall()
    misses, by_day = {}, {}
    for r in rows:
        if r["status"] in ("missed", "skipped"):
            misses[r["title"]] = misses.get(r["title"], 0) + 1
        by_day.setdefault(date.fromisoformat(r["date"]).weekday(), []).append(r["status"])
    rates = {d: streaks.completion_rate(v) for d, v in by_day.items()}
    rates = {d: v for d, v in rates.items() if v is not None}
    worst = min(rates, key=rates.get) if rates and min(rates.values()) < 1 else None
    return {
        "from": start.isoformat(), "to": end.isoformat(),
        "completion_rate": streaks.completion_rate([r["status"] for r in rows]),
        "done": sum(r["status"] == "done" for r in rows),
        "misses": misses,
        "unverified": sum(r["status"] == "unverified" for r in rows),
        "worst_day": None if worst is None else WEEKDAYS[worst],
        "streaks": {t["title"]: tasks.streak(db, user_id, t["id"]).current
                    for t in tasks.list_tasks(db, user_id)},
    }
