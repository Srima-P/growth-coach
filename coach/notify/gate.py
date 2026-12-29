"""The only way messages leave the app. All sending rules live here."""
import json
import logging
from datetime import timedelta

from .. import clock
from .senders import NotSent

log = logging.getLogger(__name__)
DAILY_CAP = 3


class Gate:
    def __init__(self, db, user_id, send_telegram, send_email):
        self.db, self.user_id = db, user_id
        self.senders = {"telegram": send_telegram, "email": send_email}

    def paused(self) -> bool:
        return bool(self.db.execute("SELECT paused FROM users WHERE id=?",
                                    (self.user_id,)).fetchone()[0])

    def used_today(self) -> int:
        return self.db.execute(
            "SELECT COUNT(*) FROM outbox WHERE user_id=? AND proactive=1 "
            "AND status!='failed' AND substr(created_at,1,10)=?",
            (self.user_id, clock.today().isoformat())).fetchone()[0]

    def remaining(self, key: str = "") -> int:
        cap, today = DAILY_CAP, clock.today()
        if today.weekday() == 6 and not key.startswith("report:"):
            monday = today - timedelta(6)
            sent = self.db.execute(
                "SELECT 1 FROM outbox WHERE dedupe_key LIKE 'report:%' AND created_at>=?",
                (monday.isoformat(),)).fetchone()
            if not sent:
                cap -= 1  # hold one slot for the Sunday report
        return max(0, cap - self.used_today())

    def blocked(self, key: str):
        """Why a proactive message may not be sent now, or None."""
        if self.paused():
            return "paused"
        if not 7 <= clock.now().hour < 22:
            return "quiet hours"
        if not self.remaining(key):
            return "daily limit reached"
        return None

    async def send(self, channel, text, key, proactive=True, buttons=None) -> str:
        if proactive and (why := self.blocked(key)):
            return f"not sent: {why}"
        # Claim the key before sending, so a restart can never send it twice.
        with self.db:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO outbox(user_id,channel,proactive,dedupe_key,body,"
                "status,created_at) VALUES (?,?,?,?,?,'sending',?)",
                (self.user_id, channel, int(proactive), key,
                 json.dumps(text), clock.now().isoformat()))
        if not cur.rowcount:
            return "not sent: duplicate"
        try:
            await self.senders[channel](text, buttons)
        except NotSent as e:
            log.error("Email not sent: %s", e)
            with self.db:  # certainly not delivered, so allow a retry
                self.db.execute("DELETE FROM outbox WHERE dedupe_key=?", (key,))
            return "not sent: email unavailable"
        except Exception as e:
            log.error("Send failed (%s)", type(e).__name__)
            self._status(key, "failed")
            return "not sent: send failed"
        self._status(key, "sent")
        return "sent"

    def _status(self, key, status):
        with self.db:
            self.db.execute("UPDATE outbox SET status=?, sent_at=? WHERE dedupe_key=?",
                            (status, clock.now().isoformat(), key))
