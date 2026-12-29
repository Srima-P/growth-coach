import asyncio

from test_agent import FakeLLM, make

from coach.bot.commands import handle
from coach.charts import Photo
from coach.core import tasks


def test_chart_and_confirmed_action(monkeypatch):
    monkeypatch.setenv("COACH_NOW", "2026-12-26T18:00")
    llm = FakeLLM([("send_chart", {"reason": "asked"}),
                   ("propose_action", {"action": "done", "task_id": 1, "reason": "said so"})])
    app, _, _ = make(llm)
    tasks.add(app.db, 1, "Read")
    chart, confirm = asyncio.run(handle(app, "chart please, and I finished reading"))
    assert isinstance(chart[0], Photo) and chart[0].png.startswith(b"\x89PNG")
    status = lambda: app.db.execute("SELECT status FROM task_runs").fetchone()[0]
    assert status() == "pending"  # nothing changes before Confirm
    asyncio.run(handle(app, confirm[1][0][0][1]))
    assert status() == "done"
