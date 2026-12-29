import logging

from telegram import Update
from telegram.ext import (Application, CallbackQueryHandler, ContextTypes, MessageHandler,
                          filters)

from .. import config, scheduler
from ..app import App
from ..charts import Photo
from ..notify import senders
from .commands import handle

log = logging.getLogger(__name__)


def allowed(update: Update) -> bool:
    chat, user = update.effective_chat, update.effective_user
    return bool(config.CHAT_ID and chat and user
                and chat.id == config.CHAT_ID and user.id == config.CHAT_ID)


def run():
    async def respond(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not allowed(update):
            return
        query = update.callback_query
        if query:
            try:
                await query.answer()
            except Exception:
                log.warning("Old button tap")
        text = query.data if query else update.effective_message.text
        for reply, buttons in await handle(context.bot_data["app"], text):
            if isinstance(reply, Photo):
                await context.bot.send_photo(config.CHAT_ID, reply.png, caption=reply.caption,
                                             reply_markup=senders.markup(buttons))
                continue
            await context.bot.send_message(config.CHAT_ID, reply[:4000],
                                           reply_markup=senders.markup(buttons))

    async def tick(context: ContextTypes.DEFAULT_TYPE):
        await scheduler.cycle(context.bot_data["app"])

    async def on_error(update, context):
        log.error("Error: %s: %s", type(context.error).__name__, context.error)

    async def setup(application):
        application.bot_data["app"] = App(
            config.DB_PATH, senders.telegram_sender(application.bot), senders.send_email)
        application.job_queue.run_repeating(
            tick, interval=1800, first=5, job_kwargs={"misfire_grace_time": 600})
        log.info("Growth Coach is running. Send /help to your bot.")

    application = Application.builder().token(config.BOT_TOKEN).post_init(setup).build()
    application.add_handler(MessageHandler(filters.TEXT, respond))
    application.add_handler(CallbackQueryHandler(respond))
    application.add_error_handler(on_error)
    application.run_polling(drop_pending_updates=False)
