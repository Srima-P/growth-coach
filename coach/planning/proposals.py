"""Plan changes wait here until you approve them."""
import json

from .. import clock
from ..core import tasks

FIELDS = ("title", "type", "schedule", "due_time", "priority", "target_count")


def _clean(item: dict) -> dict:
    t = {k: item[k] for k in FIELDS if item.get(k) is not None}
    tasks._validate(t)
    if t.get("type", "manual") not in ("manual", "leetcode"):
        raise ValueError("Bad task type")
    if t.get("priority", 2) not in (1, 2, 3):
        raise ValueError("Priority must be 1, 2 or 3")
    if not isinstance(t.get("target_count", 1), int) or t.get("target_count", 1) < 1:
        raise ValueError("target_count must be a positive whole number")
    return t


def _insert(db, user_id, kind, payload) -> int:
    with db:
        return db.execute(
            "INSERT INTO proposals(user_id,kind,payload_json,status,created_at) "
            "VALUES (?,?,?,'pending',?)",
            (user_id, kind, json.dumps(payload), clock.now().isoformat())).lastrowid


def propose_tasks(db, user_id, goal: str, items: list) -> int:
    clean = [_clean(i) for i in items[:8]]
    if not clean or any("title" not in t for t in clean):
        raise ValueError("Each task needs a title")
    return _insert(db, user_id, "tasks", {"goal": goal, "tasks": clean})


def propose_reschedule(db, user_id, task_id: int, schedule=None, due_time=None) -> int:
    tasks.get(db, user_id, task_id)
    change = _clean({"schedule": schedule, "due_time": due_time})
    if not change:
        raise ValueError("Nothing to change")
    for p in pending(db, user_id):
        if json.loads(p["payload_json"]).get("task_id") == task_id:
            raise ValueError("A change for this task is already waiting")
    return _insert(db, user_id, "reschedule", {"task_id": task_id, "change": change})


def pending(db, user_id):
    return db.execute("SELECT * FROM proposals WHERE user_id=? AND status='pending'",
                      (user_id,)).fetchall()


def describe(db, user_id, pid):
    row = db.execute("SELECT * FROM proposals WHERE id=? AND user_id=?",
                     (pid, user_id)).fetchone()
    data = json.loads(row["payload_json"])
    if row["kind"] == "tasks":
        lines = [f"Proposal {pid} for goal: {data['goal']}"]
        lines += [f"- {t['title']} ({t.get('schedule', 'daily')} {t.get('due_time', '21:00')}, "
                  f"{t.get('type', 'manual')}, P{t.get('priority', 2)}, "
                  f"x{t.get('target_count', 1)})" for t in data["tasks"]]
    else:
        title = tasks.get(db, user_id, data["task_id"])["title"]
        lines = [f"Proposal {pid}: change '{title}' to " +
                 ", ".join(f"{k}={v}" for k, v in data["change"].items())]
    buttons = [[("Approve", f"/approve {pid}"), ("Reject", f"/reject {pid}")]]
    return "\n".join(lines), buttons


def decide(db, user_id, pid: int, approve: bool) -> str:
    row = db.execute("SELECT * FROM proposals WHERE id=? AND user_id=? AND status='pending'",
                     (pid, user_id)).fetchone()
    if not row:
        return "That proposal is not waiting for an answer."
    data = json.loads(row["payload_json"])
    if approve and row["kind"] == "reschedule":
        tasks.edit(db, user_id, data["task_id"], **data["change"])
    elif approve:
        with db:
            goal = db.execute(
                "INSERT INTO goals(user_id,text,status,created_at) VALUES (?,?,'active',?)",
                (user_id, data["goal"], clock.now().isoformat())).lastrowid
        for t in data["tasks"]:
            tid = tasks.add(db, user_id, **t)
            with db:
                db.execute("UPDATE tasks SET goal_id=? WHERE id=?", (goal, tid))
    with db:
        db.execute("UPDATE proposals SET status=?, decided_at=? WHERE id=?",
                   ("approved" if approve else "rejected", clock.now().isoformat(), pid))
    return "Applied." if approve else "Rejected. Nothing changed."
