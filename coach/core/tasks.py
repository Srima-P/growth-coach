from datetime import date, time, timedelta

from .. import clock
from . import streaks

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
EDITABLE = {"title", "type", "schedule", "due_time", "priority", "target_count"}


def is_scheduled(schedule: str, day: date) -> bool:
    if schedule.startswith("once:"):
        return day == date.fromisoformat(schedule[5:])
    named = {"daily": DAYS, "weekdays": DAYS[:5], "weekends": DAYS[5:]}
    days = named.get(schedule) or schedule.split(",")
    if not set(days) <= set(DAYS):
        raise ValueError(f"Bad schedule: {schedule}")
    return DAYS[day.weekday()] in days


def _validate(fields: dict):
    if "title" in fields and not fields["title"].strip():
        raise ValueError("Title is empty")
    if "schedule" in fields:
        is_scheduled(fields["schedule"], clock.today())
        s = fields["schedule"]
        if s.startswith("once:") and date.fromisoformat(s[5:]) < clock.today():
            raise ValueError("That date is in the past")
    if "due_time" in fields:
        fields["due_time"] = time.fromisoformat(fields["due_time"]).strftime("%H:%M")


def get(db, user_id, task_id):
    row = db.execute("SELECT * FROM tasks WHERE id=? AND user_id=? AND archived_at IS NULL",
                     (task_id, user_id)).fetchone()
    if not row:
        raise ValueError(f"No task {task_id}")
    return row


def list_tasks(db, user_id):
    return db.execute("SELECT * FROM tasks WHERE user_id=? AND archived_at IS NULL "
                      "ORDER BY priority, due_time, id", (user_id,)).fetchall()


def sync(db, user_id):
    """Create runs for scheduled days up to today; past pending ones become missed."""
    today = clock.today()
    with db:
        for t in list_tasks(db, user_id):
            last = t["synced_through"]
            day = (date.fromisoformat(last) + timedelta(1) if last
                   else date.fromisoformat(t["created_at"][:10]))
            while day <= today:
                if is_scheduled(t["schedule"], day):
                    db.execute("INSERT OR IGNORE INTO task_runs(user_id,task_id,date) "
                               "VALUES (?,?,?)", (user_id, t["id"], day.isoformat()))
                day += timedelta(1)
            db.execute("UPDATE tasks SET synced_through=? WHERE id=?",
                       (today.isoformat(), t["id"]))
        db.execute("UPDATE task_runs SET status='missed', source='auto' "
                   "WHERE user_id=? AND status='pending' AND date<? "
                   "AND task_id IN (SELECT id FROM tasks WHERE type='manual')",
                   (user_id, today.isoformat()))


def add(db, user_id, title, type="manual", schedule="daily", due_time="21:00",
        priority=2, target_count=1) -> int:
    f = dict(title=title, type=type, schedule=schedule, due_time=due_time,
             priority=priority, target_count=target_count)
    _validate(f)
    with db:
        cur = db.execute(
            f"INSERT INTO tasks(user_id,created_at,{','.join(f)}) VALUES (?,?,?,?,?,?,?,?)",
            (user_id, clock.now().isoformat(), *f.values()))
    sync(db, user_id)
    return cur.lastrowid


def edit(db, user_id, task_id, **fields):
    if not fields or not set(fields) <= EDITABLE:
        raise ValueError("Nothing valid to edit")
    _validate(fields)
    sync(db, user_id)  # settle history under the old schedule first
    task = get(db, user_id, task_id)
    today = clock.today()
    with db:
        db.execute(f"UPDATE tasks SET {','.join(k + '=?' for k in fields)} WHERE id=?",
                   (*fields.values(), task_id))
        if "schedule" in fields and fields["schedule"] != task["schedule"]:
            db.execute("DELETE FROM task_runs WHERE task_id=? AND date=? AND status='pending'",
                       (task_id, today.isoformat()))
            db.execute("UPDATE tasks SET synced_through=? WHERE id=?",
                       ((today - timedelta(1)).isoformat(), task_id))
    sync(db, user_id)


def delete(db, user_id, task_id):
    """Archive the task; history is kept."""
    sync(db, user_id)
    get(db, user_id, task_id)
    with db:
        db.execute("DELETE FROM task_runs WHERE task_id=? AND status='pending'", (task_id,))
        db.execute("UPDATE tasks SET archived_at=? WHERE id=?",
                   (clock.now().isoformat(), task_id))


def mark(db, user_id, task_id, status, day=None, source="user"):
    """Mark today's run, or a past one (to correct it)."""
    if status not in ("done", "skipped", "unverified"):
        raise ValueError(f"Bad status: {status}")
    sync(db, user_id)
    get(db, user_id, task_id)
    day = (date.fromisoformat(day) if day else clock.today()).isoformat()
    with db:
        cur = db.execute("UPDATE task_runs SET status=?, source=?, resolved_at=? "
                         "WHERE task_id=? AND date=?",
                         (status, source, clock.now().isoformat(), task_id, day))
    if not cur.rowcount:
        raise ValueError(f"Task {task_id} is not scheduled on {day}")


def streak(db, user_id, task_id) -> streaks.Streak:
    sync(db, user_id)
    rows = db.execute("SELECT date,status FROM task_runs WHERE task_id=? AND user_id=?",
                      (task_id, user_id)).fetchall()
    return streaks.compute([tuple(r) for r in rows], clock.today().isoformat()[:7])
