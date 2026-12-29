import logging

from .. import clock
from ..core import tasks
from .platforms import FETCHERS

log = logging.getLogger(__name__)


async def check(db, user_id, fetchers=None) -> dict:
    """Fetch submissions, settle platform runs, and report what needs asking."""
    fetchers = fetchers or FETCHERS
    tasks.sync(db, user_id)
    today, now = clock.today().isoformat(), clock.now()
    result = {"new": [], "ask": [], "errors": []}
    runs = db.execute(
        "SELECT r.id, r.date, r.status, t.id task_id, t.title, t.type, t.due_time, "
        "t.target_count FROM task_runs r JOIN tasks t ON t.id=r.task_id "
        "WHERE r.user_id=? AND r.status IN ('pending','unverified') AND t.type!='manual'",
        (user_id,)).fetchall()
    for platform, fetch in fetchers.items():
        mine = [r for r in runs if r["type"] == platform]
        if not mine:
            continue
        try:
            subs, limit = await fetch()
        except Exception as e:
            log.warning("%s check failed: %s", platform, e)
            result["errors"].append(platform)
            for r in mine:
                due = r["date"] < today or now.strftime("%H:%M") >= r["due_time"]
                if r["status"] == "pending" and due:
                    _unverified(db, r, result)
            continue
        with db:
            for s in subs:
                cur = db.execute(
                    "INSERT OR IGNORE INTO submissions(user_id,platform,external_id,"
                    "problem_key,verdict,tags,rating,submitted_at) VALUES (?,?,?,?,?,?,?,?)",
                    (user_id, platform, s["external_id"], s["problem_key"], s["verdict"],
                     s["tags"], s["rating"], s["submitted_at"]))
                if cur.rowcount and s["verdict"] == "OK" and s["submitted_at"][:10] == today:
                    result["new"].append(f"{platform}:{s['external_id']}")
        oldest = min((s["submitted_at"][:10] for s in subs), default=today)
        for r in mine:
            count = db.execute(
                "SELECT COUNT(DISTINCT problem_key) FROM submissions WHERE user_id=? AND "
                "platform=? AND verdict='OK' AND substr(submitted_at,1,10)=?",
                (user_id, platform, r["date"])).fetchone()[0]
            if count >= r["target_count"]:
                _set(db, r["id"], "done")
            elif r["date"] < today and r["status"] == "pending":
                if len(subs) >= limit and oldest >= r["date"]:
                    _unverified(db, r, result)  # history too short to be sure
                else:
                    _set(db, r["id"], "missed")
    return result


def _set(db, run_id, status):
    with db:
        db.execute("UPDATE task_runs SET status=?, source='auto', resolved_at=? WHERE id=?",
                   (status, clock.now().isoformat(), run_id))


def _unverified(db, run, result):
    _set(db, run["id"], "unverified")
    result["ask"].append((run["task_id"], run["title"], run["date"]))
