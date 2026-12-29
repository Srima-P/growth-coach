"""Progress chart as a PNG, drawn from numbers computed by code."""
from dataclasses import dataclass
from datetime import timedelta
from io import BytesIO

from matplotlib.figure import Figure

from . import clock
from .core import tasks


@dataclass
class Photo:
    png: bytes
    caption: str


def progress(db, user_id) -> Photo:
    tasks.sync(db, user_id)
    days = [clock.today() - timedelta(n) for n in range(6, -1, -1)]
    groups = [("Done", "#2e9e5b", ("done",)), ("Missed/skipped", "#d9534f", ("missed", "skipped")),
              ("Pending/unverified", "#bbbbbb", ("pending", "unverified"))]
    fig = Figure(figsize=(8, 8), dpi=120, layout="constrained")
    top, bottom = fig.subplots(2)
    base = [0] * 7
    labels = [d.strftime("%a %d") for d in days]
    for name, color, statuses in groups:
        marks = ",".join("?" * len(statuses))
        counts = [db.execute(
            f"SELECT COUNT(*) FROM task_runs r JOIN tasks t ON t.id=r.task_id "
            f"WHERE r.user_id=? AND t.archived_at IS NULL AND r.date=? AND r.status IN ({marks})",
            (user_id, d.isoformat(), *statuses)).fetchone()[0] for d in days]
        top.bar(labels, counts, bottom=base, color=color, label=name)
        base = [a + b for a, b in zip(base, counts)]
    top.set_title("Last 7 days")
    top.set_ylim(0, max(base + [1]) * 1.4)
    top.yaxis.get_major_locator().set_params(integer=True)
    top.legend(loc="upper left")

    rows = tasks.list_tasks(db, user_id)
    streaks = [tasks.streak(db, user_id, t["id"]).current for t in rows]
    names = [f"{t['id']}. {t['title'][:28]}" for t in rows]
    bars = bottom.barh(names, streaks, color="#3b7dd8")
    bottom.bar_label(bars, padding=3)
    bottom.invert_yaxis()
    bottom.set_xlim(0, max(streaks + [1]) * 1.15)
    bottom.xaxis.get_major_locator().set_params(integer=True)
    bottom.set_title("Current streaks (days)")
    out = BytesIO()
    fig.savefig(out, format="png")
    return Photo(out.getvalue(), "Your progress")
