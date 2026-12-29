import pytest

from coach.core import tasks
from coach.core.streaks import completion_rate, compute
from coach.db.connection import connect


@pytest.fixture
def db():
    d = connect(":memory:")
    yield d
    d.close()


@pytest.fixture
def at(monkeypatch):
    def set_day(day):
        monkeypatch.setenv("COACH_NOW", f"{day}T09:00")
    set_day("2026-12-21")  # a Monday
    return set_day


def runs(*statuses, month="2026-12"):
    return [(f"{month}-{i:02}", s) for i, s in enumerate(statuses, 1)]


def test_two_freezes_then_break():
    s = compute(runs("done", "missed", "skipped", "done"), "2026-12")
    assert (s.current, s.freezes_left) == (2, 0)
    s = compute(runs("done", "missed", "missed", "missed"), "2026-12")
    assert (s.current, s.best) == (0, 1)


def test_freezes_reset_each_month():
    r = runs("done", "missed", "missed", month="2026-11") + runs("missed", "missed")
    assert compute(r, "2026-12").current == 1


def test_no_freeze_wasted_without_streak():
    assert compute(runs("missed", "missed"), "2026-12").freezes_left == 2


def test_unverified_and_pending_are_neutral():
    s = compute(runs("done", "unverified", "done", "pending"), "2026-12")
    assert (s.current, s.unverified) == (2, 1)


def test_completion_rate():
    assert completion_rate(["done", "missed", "pending", "unverified"]) == 0.5
    assert completion_rate([]) is None


def test_rest_days_do_not_break(db, at):
    i = tasks.add(db, 1, "DP", schedule="mon,wed")
    tasks.mark(db, 1, i, "done")
    at("2026-12-23")
    tasks.mark(db, 1, i, "done")
    s = tasks.streak(db, 1, i)
    assert (s.current, s.freezes_left) == (2, 2)


def test_downtime_counts_as_missed(db, at):
    i = tasks.add(db, 1, "Read")
    tasks.mark(db, 1, i, "done")
    at("2026-12-25")  # 22, 23, 24 missed; 25 still pending
    assert tasks.streak(db, 1, i).current == 0


def test_schedule_edit_keeps_history(db, at):
    i = tasks.add(db, 1, "Read")
    tasks.mark(db, 1, i, "done")
    at("2026-12-22")
    tasks.edit(db, 1, i, schedule="weekends")
    dates = [r[0] for r in db.execute("SELECT date FROM task_runs")]
    assert dates == ["2026-12-21"]


def test_edit_delete_and_errors(db, at):
    i = tasks.add(db, 1, "Read", due_time="08:30")
    tasks.edit(db, 1, i, title="Read more", priority=1)
    assert tasks.list_tasks(db, 1)[0]["title"] == "Read more"
    with pytest.raises(ValueError):
        tasks.add(db, 1, "x", schedule="funday")
    with pytest.raises(ValueError):
        tasks.mark(db, 1, i, "done", "2026-12-30")
    with pytest.raises(ValueError):
        tasks.mark(db, 2, i, "done")  # another user's task
    tasks.delete(db, 1, i)
    assert tasks.list_tasks(db, 1) == []
