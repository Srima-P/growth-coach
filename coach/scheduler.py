"""One cycle every 30 minutes. Every send is keyed, so repeats are harmless."""
import logging

from . import clock
from .agent.tools import task_view
from .planning import report
from .verify import service

log = logging.getLogger(__name__)


async def cycle(app):
    result = await service.check(app.db, app.user_id)
    app.agent.learn()
    await ask_unverified(app)
    await report.send_if_due(app.db, app.user_id, app.gate, app.agent.insight)
    now = clock.now()
    if app.gate.paused() or not 7 <= now.hour < 22:
        return
    if result["new"]:
        await app.agent.run("submission", f"sub:{max(result['new'])}",
                            "New accepted submissions today")
    key = f"tick:{now:%Y-%m-%dT%H}"
    seen = app.db.execute("SELECT 1 FROM decisions WHERE state_json LIKE ?",
                          (f'%"{key}"%',)).fetchone()
    pending = any(t["today"] == "pending" for t in task_view(app.db, app.user_id))
    if pending and not seen and app.gate.remaining(f"{key}:telegram"):
        await app.agent.run("schedule", key, "Hourly review")


async def ask_unverified(app):
    """Ask about each unverified run once; retried later if quiet or over the cap."""
    rows = app.db.execute(
        "SELECT r.task_id, r.date, t.title FROM task_runs r JOIN tasks t ON t.id=r.task_id "
        "WHERE r.user_id=? AND r.status='unverified' AND t.archived_at IS NULL "
        "ORDER BY r.date DESC", (app.user_id,)).fetchall()
    for r in rows:
        buttons = [[("Yes, done", f"/done {r['task_id']} {r['date']}"),
                    ("No", f"/skip {r['task_id']} {r['date']}")]]
        result = await app.gate.send(
            "telegram", f"I could not verify '{r['title']}' for {r['date']}. Did you do it?",
            f"ask:{r['task_id']}:{r['date']}", buttons=buttons)
        if result == "sent":
            return  # one question per cycle
