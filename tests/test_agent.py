import asyncio
from types import SimpleNamespace as NS

import pytest

from coach import scheduler
from coach.app import App
from coach.bot.commands import handle
from coach.core import tasks
from coach.planning import proposals, report
from coach.verify import service


class Sent(list):
    async def __call__(self, text, buttons=None):
        self.append(text)


class FakeLLM:
    def __init__(self, *turns):
        self.turns = list(turns)
        self.messages = self

    async def create(self, **kwargs):
        calls = self.turns.pop(0) if self.turns else []
        blocks = [NS(type="tool_use", id=str(i), name=n, input=a)
                  for i, (n, a) in enumerate(calls)]
        return NS(content=blocks, stop_reason="tool_use" if blocks else "end_turn")


@pytest.fixture
def at(monkeypatch):
    def set_time(value):
        monkeypatch.setenv("COACH_NOW", value)
    set_time("2026-12-21T18:00")
    return set_time


def make(llm=None, path=":memory:"):
    tg, mail = Sent(), Sent()
    return App(path, tg, mail, llm), tg, mail


def test_cap_quiet_hours_and_pause(at):
    app, tg, _ = make()
    send = lambda k: asyncio.run(app.gate.send("telegram", "hi", k))
    assert [send(k) for k in "abcd"][-1] == "not sent: daily limit reached"
    at("2026-12-22T22:00")
    assert send("e") == "not sent: quiet hours"
    at("2026-12-22T07:00")
    asyncio.run(handle(app, "/pause"))
    assert send("f") == "not sent: paused"
    asyncio.run(handle(app, "/resume"))
    assert send("f") == "sent" and len(tg) == 4


def test_no_duplicate_after_restart(at, tmp_path):
    path = str(tmp_path / "c.db")
    app, tg, _ = make(path=path)
    asyncio.run(app.gate.send("telegram", "hi", "same"))
    app2, tg2, _ = make(path=path)
    assert asyncio.run(app2.gate.send("telegram", "hi", "same")) == "not sent: duplicate"
    assert tg2 == []


def test_fallback_reminder_and_log(at):
    at("2026-12-21T21:00")
    app, tg, _ = make()
    tasks.add(app.db, 1, "Read")
    asyncio.run(scheduler.cycle(app))
    asyncio.run(scheduler.cycle(app))
    assert tg == ["Reminder, still pending: Read"]
    assert app.db.execute("SELECT COUNT(*) FROM decisions WHERE reason!=''").fetchone()[0]


def test_agent_tools_and_outcome(at):
    llm = FakeLLM([("send_telegram", {"text": "Go", "task_id": 1, "reason": "due"})])
    app, tg, _ = make(llm)
    tasks.add(app.db, 1, "Read")
    asyncio.run(app.agent.run("schedule", "tick:x"))
    tasks.mark(app.db, 1, 1, "done")
    at("2026-12-21T20:30")
    app.agent.learn()
    assert tg == ["Go"]
    assert "done within 2h" in app.db.execute("SELECT text FROM notes").fetchone()[0]


def test_plan_needs_approval(at):
    llm = FakeLLM([("propose_tasks", {"goal": "DP", "reason": "asked", "tasks": [
        {"title": "1 DP problem", "schedule": "daily"}]})])
    app, _, _ = make(llm)
    replies = asyncio.run(handle(app, "/goal get better at DP"))
    assert replies[0][1] and not tasks.list_tasks(app.db, 1)
    assert asyncio.run(handle(app, "/approve 1"))[0][0] == "Applied."
    assert tasks.list_tasks(app.db, 1)[0]["title"] == "1 DP problem"
    assert proposals.decide(app.db, 1, 1, True).startswith("That proposal")


def test_verification(at):
    app, tg, _ = make()
    tasks.add(app.db, 1, "LC", type="leetcode", due_time="17:00")

    async def down():
        raise RuntimeError("down")

    async def solved():
        return [dict(external_id="1", problem_key="two-sum", verdict="OK", tags="",
                     rating=None, submitted_at="2026-12-21T12:00:00+05:30")], 20

    status = lambda: app.db.execute("SELECT status FROM task_runs").fetchone()[0]
    asyncio.run(service.check(app.db, 1, {"leetcode": down}))
    assert status() == "unverified"
    asyncio.run(scheduler.ask_unverified(app))
    assert "Did you do it?" in tg[0]
    asyncio.run(service.check(app.db, 1, {"leetcode": solved}))
    assert status() == "done"


def test_weekly_report_once(at):
    app, _, mail = make()
    tasks.add(app.db, 1, "Read")
    at("2026-12-27T19:00")  # Sunday
    for _ in range(2):
        asyncio.run(report.send_if_due(app.db, 1, app.gate))
    assert len(mail) == 1 and "Change to try:" in mail[0]


def test_only_my_chat(monkeypatch):
    from coach import config
    from coach.bot.telegram_bot import allowed
    monkeypatch.setattr(config, "CHAT_ID", 42)
    who = lambda i: NS(effective_chat=NS(id=i), effective_user=NS(id=i))
    assert allowed(who(42)) and not allowed(who(7))
