import asyncio
import json

import httpx

from coach.agent.gemini import Gemini
from coach.app import App
from coach.core import tasks


def test_tool_loop_echoes_signature():
    seen = []
    call = {"role": "assistant", "tool_calls": [{
        "id": "c1", "type": "function",
        "extra_content": {"google": {"thought_signature": "sig"}},
        "function": {"name": "get_tasks", "arguments": '{"reason": "look"}'}}]}

    def reply(request):
        seen.append(json.loads(request.content))
        msg = call if len(seen) == 1 else {"role": "assistant", "content": "All good"}
        return httpx.Response(200, json={"choices": [{"message": msg}]})

    async def send(*a):
        pass

    llm = Gemini("k", httpx.AsyncClient(transport=httpx.MockTransport(reply)))
    app = App(":memory:", send, send, llm)
    tasks.add(app.db, 1, "Read")
    assert asyncio.run(app.agent.run("message", "m", "hi")) == [("All good", None)]
    assert seen[1]["messages"][2] == call
    assert seen[1]["messages"][3]["tool_call_id"] == "c1"
