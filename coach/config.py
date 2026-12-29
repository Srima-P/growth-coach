import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")  # tolerates Notepad's BOM


def env(name: str, default: str = "") -> str:
    value = os.getenv(name, "").strip()
    return default if not value or value.startswith("PUT_") else value


DB_PATH = env("DB_PATH", "coach.db")
TZ = ZoneInfo(env("TIMEZONE", "Asia/Kolkata"))
BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
CHAT_ID = int(env("TELEGRAM_CHAT_ID", "0"))
CF_HANDLE = env("CF_HANDLE")
LC_USERNAME = env("LC_USERNAME")
GMAIL_ADDRESS = env("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = env("GMAIL_APP_PASSWORD").replace(" ", "")
GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.1-flash-lite")
API_KEY = env("ANTHROPIC_API_KEY")
MODEL = env("ANTHROPIC_MODEL", "claude-haiku-5-5")
