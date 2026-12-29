"""Fetch accepted submissions. Each returns (submissions, fetch_limit)."""
from datetime import datetime

import httpx

from .. import config

LC_QUERY = """query recent($username: String!, $limit: Int!) {
  recentAcSubmissionList(username: $username, limit: $limit) {
    id titleSlug timestamp } }"""


def _when(ts):
    return datetime.fromtimestamp(int(ts), config.TZ).isoformat()


async def codeforces():
    if not config.CF_HANDLE:
        raise RuntimeError("CF_HANDLE is not set")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get("https://codeforces.com/api/user.status",
                        params={"handle": config.CF_HANDLE, "from": 1, "count": 100})
    data = r.json()
    if data.get("status") != "OK":
        raise RuntimeError(data.get("comment", "Codeforces error"))
    subs = []
    for s in data["result"]:
        p = s["problem"]
        subs.append(dict(
            external_id=str(s["id"]),
            problem_key=f"{p.get('contestId', '')}{p.get('index', '')}",
            verdict=s.get("verdict"), tags=",".join(p.get("tags", [])),
            rating=p.get("rating"), submitted_at=_when(s["creationTimeSeconds"])))
    return subs, 100


async def leetcode():
    if not config.LC_USERNAME:
        raise RuntimeError("LC_USERNAME is not set")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            "https://leetcode.com/graphql/",
            json={"query": LC_QUERY,
                  "variables": {"username": config.LC_USERNAME, "limit": 20}},
            headers={"Referer": "https://leetcode.com", "User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    body = r.json()
    items = (body.get("data") or {}).get("recentAcSubmissionList")
    if body.get("errors") or items is None:
        raise RuntimeError("LeetCode returned no data")
    return [dict(external_id=str(i["id"]), problem_key=i["titleSlug"], verdict="OK",
                 tags="", rating=None, submitted_at=_when(i["timestamp"]))
            for i in items], 20


FETCHERS = {"codeforces": codeforces, "leetcode": leetcode}
