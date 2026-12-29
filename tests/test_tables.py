import asyncio

from test_agent import make

from coach import tables
from coach.bot.commands import handle
from coach.core import tasks


def test_two_tables(monkeypatch):
    monkeypatch.setenv("COACH_NOW", "2026-12-26T18:00")
    app, _, _ = make()
    tasks.add(app.db, 1, "Read")
    tasks.add(app.db, 1, "Assignment", schedule="once:2027-01-09", due_time="21:00")
    repeating, once = tables.rows(app.db, 1)
    assert repeating[0][1:5] == ["Read", "26 Dec 2026", "Not done", "21:00"]
    assert once[0][2:] == ["09 Jan 2027", "Upcoming", "21:00", "14d 3h"]
    for cmd in ("/list", "/check"):
        photo, buttons = asyncio.run(handle(app, cmd))[0]
        assert photo.png.startswith(b"\x89PNG") and len(buttons) == 1
