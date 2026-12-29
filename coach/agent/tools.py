import json
from datetime import timedelta

import httpx

from .. import charts, clock, config, tables
from ..core import stats, tasks
from ..planning import proposals
from ..verify import service


def _tool(name, desc, props=None, required=()):
    props = dict(props or {})
    props["reason"] = {"type": "string", "description": "One sentence: why"}
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props,
                             "required": [*required, "reason"]}}


S, I = {"type": "string"}, {"type": "integer"}
TASK = {"type": "object", "required": ["title", "schedule"], "properties": {
    "title": S, "schedule": {"type": "string", "description":
                             "daily, weekdays, weekends, mon,thu or once:YYYY-MM-DD"},
    "due_time": {"type": "string", "description": "HH:MM"}, "priority": I,
    "type": {"type": "string", "enum": ["manual", "leetcode"]},
    "target_count": I}}
TOOLS = [
    _tool("get_tasks", "List tasks and today's status"),
    _tool("check_submissions", "Check LeetCode and Codeforces now"),
    _tool("get_streaks", "Current streak per task"),
    _tool("get_stats", "Last 7 days statistics"),
    _tool("send_telegram", "Send the user a short message",
          {"text": S, "task_id": I}, ["text"]),
    _tool("send_email", "Email the user", {"subject": S, "text": S}, ["subject", "text"]),
    _tool("propose_reschedule", "Ask the user to approve a new schedule or time",
          {"task_id": I, "schedule": S, "due_time": S}, ["task_id"]),
    _tool("propose_tasks", "Ask the user to approve new tasks for a goal",
          {"goal": S, "tasks": {"type": "array", "items": TASK}}, ["goal", "tasks"]),
    _tool("suggest_problem", "Link LeetCode practice for a topic",
          {"tag": {"type": "string", "description": "e.g. dp, graphs, greedy"},
           "rating": I}, ["tag"]),
    _tool("save_note", "Remember something useful for later", {"text": S}, ["text"]),
    _tool("show_tasks", "Show the user's tasks as tables"),
    _tool("send_chart", "Show a chart image of the last 7 days and streaks"),
    _tool("propose_action", "The user says they did, skipped or want to delete a task: "
          "show a Confirm button", {"action": {"type": "string", "enum": ["done", "skip", "delete"]},
                                    "task_id": I}, ["action", "task_id"]),
    _tool("do_nothing", "Stay silent"),
]


def task_view(db, user_id):
    tasks.sync(db, user_id)
    out = []
    for t in tasks.list_tasks(db, user_id):
        run = db.execute("SELECT status FROM task_runs WHERE task_id=? AND date=?",
                         (t["id"], clock.today().isoformat())).fetchone()
        s = tasks.streak(db, user_id, t["id"])
        out.append({"id": t["id"], "title": t["title"], "type": t["type"],
                    "schedule": t["schedule"], "due": t["due_time"],
                    "priority": t["priority"], "streak": s.current,
                    "freezes_left": s.freezes_left,
                    "today": run[0] if run else "not scheduled"})
    return out


async def codeforces_problem(db, user_id, tag, rating=None):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://codeforces.com/api/problemset.problems", params={"tags": tag})
    data = r.json()
    if data.get("status") != "OK":
        return "Codeforces is unavailable"
    solved = {x[0] for x in db.execute(
        "SELECT problem_key FROM submissions WHERE user_id=? AND platform='codeforces' "
        "AND verdict='OK'", (user_id,))}
    target = rating or 1200
    for p in data["result"]["problems"]:
        if (f"{p.get('contestId')}{p['index']}" not in solved
                and abs(p.get("rating", 0) - target) <= 100):
            return (f"{p['name']} ({p.get('rating')}) https://codeforces.com/problemset/"
                    f"problem/{p['contestId']}/{p['index']}")
    return "No match found"


class Context:
    """One agent run: executes tool calls and enforces what code must enforce."""

    def __init__(self, db, user_id, gate, trigger, key):
        self.db, self.user_id, self.gate = db, user_id, gate
        self.trigger, self.key = trigger, key
        self.proactive = trigger in ("schedule", "submission")
        self.replies = []  # (text, buttons) answering the user directly
        self.sent = False

    async def deliver(self, channel, text, buttons=None):
        result = await self.gate.send(channel, text, f"{self.key}:{channel}",
                                      self.proactive, buttons)
        self.sent = self.sent or result == "sent"
        return result

    def log(self, action, args, reason):
        followup = task = None
        if action == "send_telegram" and args.get("task_id"):
            followup = (clock.now() + timedelta(hours=2)).isoformat()
        with self.db:
            self.db.execute(
                "INSERT INTO decisions(user_id,trigger,state_json,action,args_json,reason,"
                "followup_at,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (self.user_id, self.trigger, json.dumps({"key": self.key}), action,
                 json.dumps(args), reason, followup, clock.now().isoformat()))

    async def run(self, name, args) -> str:
        args = dict(args)
        reason = str(args.pop("reason", "") or "no reason given")
        try:
            result = await self._run(name, args)
        except Exception as e:  # report bad arguments back to the model
            result = f"error: {e}"
        if name == "send_telegram" and result != "sent":
            args.pop("task_id", None)  # nothing to follow up
        self.log(name, args, f"{reason} -> {result[:100]}")
        return result

    async def _run(self, name, a) -> str:
        db, u = self.db, self.user_id
        if name in ("get_tasks", "get_streaks"):
            return json.dumps(task_view(db, u))
        if name == "get_stats":
            return json.dumps(stats.week(db, u, clock.today()))
        if name == "check_submissions":
            return json.dumps(await service.check(db, u))
        if name == "send_telegram":
            if not self.proactive:
                self.replies.append((a["text"], None))
                return "sent"
            return await self.deliver("telegram", a["text"])
        if name == "send_email":
            return await self.deliver("email", f"{a['subject']}\n{a['text']}")
        if name in ("propose_tasks", "propose_reschedule"):
            if self.proactive and (why := self.gate.blocked(f"{self.key}:telegram")):
                return f"not proposed: {why}"
            if name == "propose_tasks":
                pid = proposals.propose_tasks(db, u, a["goal"], a["tasks"])
            else:
                pid = proposals.propose_reschedule(
                    db, u, a["task_id"], a.get("schedule"), a.get("due_time"))
            text, buttons = proposals.describe(db, u, pid)
            if self.proactive:
                return await self.deliver("telegram", text, buttons)
            self.replies.append((text, buttons))
            return "shown to the user, waiting for approval"
        if name == "suggest_problem":
            if not config.CF_HANDLE:
                return f"Practise here: https://leetcode.com/tag/{a['tag'].replace(' ', '-')}/"
            return await codeforces_problem(db, u, a["tag"], a.get("rating"))
        if name == "save_note":
            with db:
                db.execute("INSERT INTO notes(user_id,text,created_at) VALUES (?,?,?)",
                           (u, a["text"][:300], clock.now().isoformat()))
            return "saved"
        if name in ("show_tasks", "send_chart", "propose_action") and self.proactive:
            return "error: only when the user asks"
        if name == "show_tasks":
            self.replies.append((tables.image(db, u), None))
            return "tables shown to the user"
        if name == "send_chart":
            self.replies.append((charts.progress(db, u), None))
            return "chart shown to the user"
        if name == "propose_action":
            action, tid = a["action"], int(a["task_id"])
            if action not in ("done", "skip", "delete"):
                return "error: unknown action"
            title = tasks.get(db, u, tid)["title"]
            cmd = f"/{action} {tid}"
            if action != "delete":
                cmd += f" {clock.today().isoformat()}"
            question = {"done": "Mark as done today", "skip": "Skip today",
                        "delete": "Delete"}[action]
            self.replies.append((f"{question}: '{title}'?",
                                 [[("Confirm", cmd), ("Cancel", "/cancel")]]))
            return "waiting for the user to tap Confirm; nothing has changed yet"
        if name == "do_nothing":
            return "ok"
        return "error: unknown tool"
