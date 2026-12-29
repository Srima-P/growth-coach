"""python -m coach [--dry-run]   |   chatid   |   doctor"""
import argparse
import asyncio
import logging
import sqlite3
from pathlib import Path

import httpx

from . import config, scheduler
from .app import App
from .notify import senders


async def dry_run():
    """Works on a copy of your data and prints instead of sending."""
    path = str(Path(config.DB_PATH).with_suffix(".dryrun.db"))
    Path(path).unlink(missing_ok=True)
    if Path(config.DB_PATH).exists():
        src, dst = sqlite3.connect(config.DB_PATH), sqlite3.connect(path)
        src.backup(dst)
        src.close()
        dst.close()
    from .bot.commands import handle
    app = App(path, senders.print_telegram, senders.print_email)
    print("Dry run. Type commands (/help), 'tick' to run a scheduler cycle, or 'quit'.")
    while True:
        try:
            line = (await asyncio.to_thread(input, "\n> ")).strip()
        except EOFError:
            break
        if line == "quit":
            break
        if line == "tick":
            await scheduler.cycle(app)
        elif line:
            for text, buttons in await handle(app, line):
                await senders.print_telegram(text, buttons)


def chat_id():
    if not config.BOT_TOKEN:
        return print("Put TELEGRAM_BOT_TOKEN in .env first.")
    data = httpx.get(f"https://api.telegram.org/bot{config.BOT_TOKEN}/getUpdates",
                     timeout=20).json()
    if not data.get("ok"):
        return print("Telegram rejected the token. Check TELEGRAM_BOT_TOKEN.")
    chats = {u["message"]["chat"]["id"] for u in data["result"] if "message" in u}
    print("\n".join(f"TELEGRAM_CHAT_ID={c}" for c in chats)
          or "No messages found. Send 'hi' to your bot, then run this again.")


async def doctor():
    """Test each key and account."""
    from .agent.loop import client
    from .verify.platforms import leetcode

    async def telegram():
        from telegram import Bot
        async with Bot(config.BOT_TOKEN) as bot:
            await bot.send_message(config.CHAT_ID, "Growth Coach test message")

    async def claude():
        await client().messages.create(model=config.MODEL, max_tokens=16,
                                       messages=[{"role": "user", "content": "hi"}])

    async def gmail():
        await senders.send_email("Growth Coach test\nEmail works.")

    for name, check in [("Telegram", telegram), ("LLM", claude), ("Gmail", gmail),
                        ("LeetCode", leetcode)]:
        try:
            await check()
            print(f"OK    {name}")
        except Exception as e:
            # Class name only for Telegram: its errors can include the token.
            print(f"FAIL  {name}: {type(e).__name__} {'' if name == 'Telegram' else e}")


def main():
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URLs contain the bot token
    p = argparse.ArgumentParser(prog="coach")
    p.add_argument("command", nargs="?", choices=["run", "chatid", "doctor"], default="run")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    if a.command == "chatid":
        chat_id()
    elif a.command == "doctor":
        asyncio.run(doctor())
    elif a.dry_run:
        asyncio.run(dry_run())
    elif not (config.BOT_TOKEN and config.CHAT_ID):
        raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env (see README).")
    else:
        from .bot.telegram_bot import run
        run()


if __name__ == "__main__":
    main()
