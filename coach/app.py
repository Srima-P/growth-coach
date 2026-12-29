from . import config
from .agent.loop import Agent, client
from .db.connection import connect
from .notify.gate import Gate


class App:
    def __init__(self, db_path, send_telegram, send_email, llm="default"):
        self.user_id = 1
        self.db = connect(db_path)
        with self.db:
            self.db.execute(
                "UPDATE users SET telegram_chat_id=?, email=?, cf_handle=?, lc_username=? "
                "WHERE id=1", (config.CHAT_ID or None, config.GMAIL_ADDRESS,
                               config.CF_HANDLE, config.LC_USERNAME))
        self.gate = Gate(self.db, self.user_id, send_telegram, send_email)
        self.agent = Agent(self.db, self.user_id, self.gate,
                           client() if llm == "default" else llm)
