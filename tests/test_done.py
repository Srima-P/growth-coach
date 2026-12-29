import asyncio

from test_agent import make

from coach.bot.commands import handle
from coach.core import tasks
from coach.verify import platforms


def test_done_needs_leetcode_proof_and_undo(monkeypatch):
    monkeypatch.setenv("COACH_NOW", "2026-12-26T18:00")
    solved = []

    async def fake():
        return solved, 20

    monkeypatch.setitem(platforms.FETCHERS, "leetcode", fake)
    app, _, _ = make()
    tasks.add(app.db, 1, "LC", type="leetcode")
    say = lambda text: asyncio.run(handle(app, text))[0][0]
    status = lambda: app.db.execute("SELECT status FROM task_runs").fetchone()[0]
    assert "Not marked" in say("/done 1") and status() == "pending"
    solved.append(dict(external_id="1", problem_key="x", verdict="OK", tags="", rating=None,
                       submitted_at="2026-12-26T17:00:00+05:30"))
    assert "Marked done" in say("/done 1") and status() == "done"
    say("/undo 1")
    assert status() == "pending"
