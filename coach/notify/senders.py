import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from .. import config
from ..charts import Photo


def markup(buttons):
    """buttons: rows of (label, command) pairs."""
    if not buttons:
        return None
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(label, callback_data=cmd) for label, cmd in row]
         for row in buttons])


def telegram_sender(bot):
    async def send(text, buttons=None):
        await bot.send_message(config.CHAT_ID, text[:4000], reply_markup=markup(buttons))
    return send


class NotSent(Exception):
    """Gmail could not be reached or refused the login, so nothing was sent."""


def _connect():
    """Try port 587, then 465. Some networks block one of them."""
    context = ssl.create_default_context()
    error = None
    for port in (587, 465):
        server = None
        try:
            if port == 465:
                server = smtplib.SMTP_SSL("smtp.gmail.com", port, timeout=30, context=context)
            else:
                server = smtplib.SMTP("smtp.gmail.com", port, timeout=30)
                server.starttls(context=context)
            server.login(config.GMAIL_ADDRESS, config.GMAIL_APP_PASSWORD)
            return server
        except (OSError, smtplib.SMTPException) as e:
            error = e
            if server:
                server.close()
            if isinstance(e, smtplib.SMTPAuthenticationError):
                break
    raise NotSent(f"{type(error).__name__}: {error}")


def _smtp(subject, body):
    if not (config.GMAIL_ADDRESS and config.GMAIL_APP_PASSWORD):
        raise NotSent("Gmail is not configured")
    msg = EmailMessage()
    msg["From"] = msg["To"] = config.GMAIL_ADDRESS  # only ever to yourself
    msg["Subject"] = subject
    msg.set_content(body)
    with _connect() as server:
        server.send_message(msg)


async def send_email(text, buttons=None):
    subject, _, body = text.partition("\n")
    await asyncio.to_thread(_smtp, subject, body or subject)


async def print_telegram(text, buttons=None):
    if isinstance(text, Photo):
        with open("chart.png", "wb") as f:
            f.write(text.png)
        text = "Chart saved to chart.png"
    print(f"\n[DRY RUN telegram]\n{text}")
    for row in buttons or []:
        print("   " + "  ".join(f"[{label}: {cmd}]" for label, cmd in row))


async def print_email(text, buttons=None):
    print(f"\n[DRY RUN email]\n{text}")
