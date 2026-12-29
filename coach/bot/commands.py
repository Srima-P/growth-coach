"""Every command, independent of Telegram so dry-run and tests can use it."""
from .. import charts, tables
from ..core import tasks
from ..planning import proposals, report
from ..agent.tools import task_view
from .. import clock
from ..verify import service

HELP = """/add title | schedule | HH:MM | priority | type | count
  e.g. /add 1 DP problem | daily | 21:00 | 1 | leetcode | 1
  Only the title is required.
/edit 2 | time=20:00 | schedule=mon,wed | title=New name
/delete 2    /list
/done 2 [YYYY-MM-DD]    /skip 2 [YYYY-MM-DD]
/undo 2  (put today back to pending)
/goal get better at DP    /pending
/approve 3    /reject 3
/check    /report    /chart    /log
/pause    /resume
Or just write to me."""
KEYS = ["title", "schedule", "due_time", "priority", "type", "target_count"]
ALIASES = {"time": "due_time", "count": "target_count"}


def _typed(key, value):
    return int(value) if key in ("priority", "target_count") else value


async def done_leetcode(app, tid, day):
    """A LeetCode task is done only if LeetCode shows it. Returns a reply."""
    db, u = app.db, app.user_id

    def status():
        row = db.execute("SELECT status FROM task_runs WHERE task_id=? AND date=?",
                         (tid, day)).fetchone()
        if not row:
            raise ValueError(f"Task {tid} is not scheduled on {day}")
        return row[0]

    tasks.sync(db, u)
    if status() == "unverified":  # LeetCode could not be checked, so take your word
        tasks.mark(db, u, tid, "done", day)
    else:
        result = await service.check(db, u)
        if status() == "unverified":
            return f"Couldn't reach LeetCode. If you did solve it, send /done {tid} {day} again."
        if status() != "done":
            if "leetcode" in result["errors"]:
                return "Couldn't reach LeetCode. Try /check later."
            return "LeetCode doesn't show enough accepted solutions for that day. Not marked."
    return f"Marked done. Streak: {tasks.streak(db, u, tid).current}"


def task_list(app):
    buttons = [[(f"Done {t['id']}", f"/done {t['id']}"), (f"Skip {t['id']}", f"/skip {t['id']}")]
               for t in task_view(app.db, app.user_id) if t["today"] in ("pending", "unverified")]
    return tables.image(app.db, app.user_id), buttons or None


async def handle(app, message: str):
    """Returns a list of (text, buttons)."""
    db, u = app.db, app.user_id
    cmd, _, rest = message.strip().partition(" ")
    cmd, rest = cmd.split("@")[0].lower(), rest.strip()
    if not cmd.startswith("/"):
        return await app.agent.run("message", f"msg:{clock.now().isoformat()}", message)
    try:
        if cmd in ("/start", "/help"):
            return [(HELP, None)]
        if cmd == "/add":
            parts = [p.strip() for p in rest.split("|")]
            fields = {k: _typed(k, v) for k, v in zip(KEYS, parts) if v}
            if "title" not in fields:
                return [("Usage: /add title | daily | 21:00", None)]
            return [(f"Added task {tasks.add(db, u, **fields)}", None)]
        if cmd == "/edit":
            tid, *parts = [p.strip() for p in rest.split("|")]
            fields = {}
            for p in parts:
                k, _, v = p.partition("=")
                k = ALIASES.get(k.strip(), k.strip())
                fields[k] = _typed(k, v.strip())
            tasks.edit(db, u, int(tid), **fields)
            return [("Updated", None)]
        if cmd == "/delete":
            tasks.delete(db, u, int(rest))
            return [("Deleted", None)]
        if cmd in ("/done", "/skip"):
            tid, *day = rest.split()
            if cmd == "/done" and tasks.get(db, u, int(tid))["type"] == "leetcode":
                when = day[0] if day else clock.today().isoformat()
                return [(await done_leetcode(app, int(tid), when), None)]
            status = "done" if cmd == "/done" else "skipped"
            tasks.mark(db, u, int(tid), status, day[0] if day else None)
            return [(f"Marked {status}. Streak: {tasks.streak(db, u, int(tid)).current}", None)]
        if cmd == "/chart":
            return [(charts.progress(db, u), None)]
        if cmd == "/cancel":
            return [("Cancelled. Nothing changed.", None)]
        if cmd == "/undo":
            tasks.sync(db, u)
            tasks.get(db, u, int(rest))
            with db:
                cur = db.execute("UPDATE task_runs SET status='pending', source=NULL, "
                                 "resolved_at=NULL WHERE task_id=? AND date=?",
                                 (int(rest), clock.today().isoformat()))
            return [("Back to pending." if cur.rowcount else "Not scheduled today.", None)]
        if cmd == "/list":
            return [task_list(app)]
        if cmd in ("/pause", "/resume"):
            with db:
                db.execute("UPDATE users SET paused=? WHERE id=?", (int(cmd == "/pause"), u))
            return [("Paused. No reminders until /resume." if cmd == "/pause"
                     else "Resumed.", None)]
        if cmd == "/goal":
            if not rest:
                return [("Usage: /goal get better at DP", None)]
            return await app.agent.run("goal", f"goal:{clock.now().isoformat()}", rest)
        if cmd == "/pending":
            return [proposals.describe(db, u, p["id"]) for p in proposals.pending(db, u)] \
                or [("Nothing waiting.", None)]
        if cmd in ("/approve", "/reject"):
            return [(proposals.decide(db, u, int(rest), cmd == "/approve"), None)]
        if cmd == "/check":
            r = await service.check(db, u)
            failed = f"\nCould not check: {', '.join(r['errors'])}" if r["errors"] else ""
            photo, buttons = task_list(app)
            photo.caption += failed
            return [(photo, buttons)]
        if cmd == "/report":
            return [(report.build(db, u, clock.today()), None)]
        if cmd == "/log":
            rows = db.execute("SELECT created_at, action, reason FROM decisions "
                              "WHERE user_id=? ORDER BY id DESC LIMIT 10", (u,)).fetchall()
            return [("\n".join(f"{r[0][5:16]} {r[1]}: {r[2]}" for r in rows)
                     or "No decisions yet.", None)]
        return [("Unknown command. /help", None)]
    except (ValueError, TypeError) as e:
        return [(f"Error: {e}", None)]
