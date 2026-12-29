"""Task list drawn as two tables: repeating and one-time."""
from datetime import date, datetime, timedelta
from io import BytesIO

from matplotlib.figure import Figure

from . import clock
from .charts import Photo
from .core import tasks

LABELS = {"done": "Done", "pending": "Not done", "missed": "Missed", "skipped": "Skipped",
          "unverified": "Unverified", "upcoming": "Upcoming"}
COLORS = {"Done": "#d4efdc", "Not done": "#fff3cd", "Missed": "#f8d7da",
          "Skipped": "#f8d7da", "Unverified": "#e2e3e5", "Upcoming": "#ffffff"}


def _short(text):
    return text if len(text) <= 30 else text[:29] + "…"


def _status(db, task_id, day):
    row = db.execute("SELECT status FROM task_runs WHERE task_id=? AND date=?",
                     (task_id, day.isoformat())).fetchone()
    return LABELS[row[0] if row else "upcoming"]


def _left(day, due, status):
    if status == "Done":
        return "-"
    end = datetime.fromisoformat(f"{day.isoformat()}T{due}").replace(tzinfo=clock.now().tzinfo)
    seconds = (end - clock.now()).total_seconds()
    if seconds < 0:
        return "Overdue"
    if seconds >= 86400:
        return f"{int(seconds // 86400)}d {int(seconds % 86400 // 3600)}h"
    return f"{int(seconds // 3600)}h {int(seconds % 3600 // 60)}m"


def rows(db, user_id):
    """(repeating, one_time) table rows."""
    tasks.sync(db, user_id)
    today, repeating, once = clock.today(), [], []
    for t in tasks.list_tasks(db, user_id):
        if t["schedule"].startswith("once:"):
            day = date.fromisoformat(t["schedule"][5:])
        else:  # today, or the next day it is scheduled
            day = next(today + timedelta(n) for n in range(8)
                       if tasks.is_scheduled(t["schedule"], today + timedelta(n)))
        status = _status(db, t["id"], day)
        row = [str(t["id"]), _short(t["title"]), day.strftime("%d %b %Y"), status, t["due_time"]]
        if t["schedule"].startswith("once:"):
            once.append((day, t["due_time"], row + [_left(day, t["due_time"], status)]))
        else:
            streak = tasks.streak(db, user_id, t["id"]).current
            repeating.append(row + [str(streak)])
    return repeating, [r for *_, r in sorted(once)]


def image(db, user_id) -> Photo:
    repeating, once = rows(db, user_id)
    groups = [("Daily and repeating tasks", "Streak", repeating),
              ("One-time tasks", "Time left", once)]
    heights = [max(len(g[2]), 1) + 2 for g in groups]
    fig = Figure(figsize=(9, 0.42 * sum(heights)), dpi=130, layout="constrained")
    axes = fig.subplots(2, gridspec_kw={"height_ratios": heights})
    for ax, (title, last, data) in zip(axes, groups):
        ax.axis("off")
        ax.set_title(title, fontweight="bold")
        data = data or [["-", "No tasks", "-", "-", "-", "-"]]
        table = ax.table(cellText=data, loc="upper center", cellLoc="center",
                         colLabels=["#", "Task", "Date", "Status", "Due by", last],
                         colWidths=[0.05, 0.40, 0.17, 0.15, 0.10, 0.13],
                         bbox=[0, 0, 1, 1])
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        for (r, c), cell in table.get_celld().items():
            if r == 0:
                cell.set_facecolor("#2f4b7c")
                cell.get_text().set_color("white")
            elif c == 3:
                cell.set_facecolor(COLORS.get(data[r - 1][3], "#ffffff"))
    out = BytesIO()
    fig.savefig(out, format="png")
    return Photo(out.getvalue(), "Your tasks. Use # with /done, /skip or /delete.")
