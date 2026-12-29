from datetime import timedelta

from .. import clock
from ..core import stats


def build(db, user_id, end, insight=None) -> str:
    w = stats.week(db, user_id, end)
    rate = w["completion_rate"]
    if w["misses"]:
        title = max(w["misses"], key=w["misses"].get)
        pattern = f"'{title}' was missed most ({w['misses'][title]} times)."
        change = f"Give '{title}' an earlier time, or a smaller target for one week."
    elif w["worst_day"]:
        pattern = f"{w['worst_day']} was your weakest day."
        change = f"Plan a lighter load on {w['worst_day']}."
    else:
        pattern = "No misses recorded." if rate is not None else "Not enough data yet."
        change = "Keep the plan as it is for another week."
    if insight:
        pattern, change = insight
    lines = [f"Growth Coach weekly report ({w['from']} to {w['to']})",
             f"Completion: {'n/a' if rate is None else f'{rate:.0%}'} ({w['done']} done)",
             "", "Streaks:"]
    lines += [f"- {t}: {n}" for t, n in w["streaks"].items()] or ["- no tasks"]
    lines += ["", "Misses:"]
    lines += [f"- {t}: {n}" for t, n in w["misses"].items()] or ["- none"]
    if w["unverified"]:
        lines.append(f"Unverified (not counted): {w['unverified']}")
    lines += ["", f"Pattern: {pattern}", f"Change to try: {change}"]
    return "\n".join(lines)


def due_week_end():
    """The Sunday whose report is due now (Sunday 19:00 through Tuesday), else None."""
    now = clock.now()
    sunday = clock.today() - timedelta((now.weekday() + 1) % 7)
    days = (clock.today() - sunday).days
    if days > 2 or (days == 0 and now.hour < 19):
        return None
    return sunday


async def send_if_due(db, user_id, gate, insight_fn=None):
    end = due_week_end()
    if not end:
        return None
    key = f"report:{end.isoformat()}"
    if gate.blocked(key) or db.execute("SELECT 1 FROM outbox WHERE dedupe_key=?",
                                       (key,)).fetchone():
        return None
    has_data = db.execute(
        "SELECT 1 FROM task_runs WHERE user_id=? AND date BETWEEN ? AND ?",
        (user_id, (end - timedelta(6)).isoformat(), end.isoformat())).fetchone()
    if not has_data:
        return None
    insight = await insight_fn(stats.week(db, user_id, end)) if insight_fn else None
    return await gate.send("email", build(db, user_id, end, insight), key)
