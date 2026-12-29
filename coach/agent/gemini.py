"""Gemini free tier, shaped like the Anthropic client the agent loop uses."""
import json
from types import SimpleNamespace as NS

import httpx

from .. import config

URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def _convert(system, messages):
    out = [{"role": "system", "content": system}] if system else []
    for m in messages:
        if isinstance(m["content"], str):
            out.append(m)
        elif m["role"] == "assistant":
            # Echo Gemini's message unchanged: it carries thought signatures.
            out.append(m["content"][0].raw)
        else:
            out += [{"role": "tool", "tool_call_id": r["tool_use_id"],
                     "content": r["content"]} for r in m["content"]]
    return out


class Gemini:
    def __init__(self, key, http=None):
        self.key = key
        self.http = http or httpx.AsyncClient(timeout=90)
        self.messages = self

    async def create(self, messages, system="", tools=None, max_tokens=4000, **_):
        body = {"model": config.GEMINI_MODEL, "max_tokens": max_tokens,
                "messages": _convert(system, messages)}
        if tools:
            body["tools"] = [{"type": "function", "function": {
                "name": t["name"], "description": t["description"],
                "parameters": t["input_schema"]}} for t in tools]
        r = await self.http.post(URL, json=body,
                                 headers={"Authorization": f"Bearer {self.key}"})
        if r.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
        msg = r.json()["choices"][0].get("message") or {}
        blocks = []
        if msg.get("content"):
            blocks.append(NS(type="text", text=msg["content"], raw=msg))
        for c in msg.get("tool_calls") or []:
            blocks.append(NS(type="tool_use", id=c["id"], name=c["function"]["name"],
                             input=json.loads(c["function"]["arguments"] or "{}"), raw=msg))
        used = any(b.type == "tool_use" for b in blocks)
        return NS(content=blocks, stop_reason="tool_use" if used else "end_turn")
