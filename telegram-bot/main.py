import asyncio
import hashlib
import logging
import os
import time

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand, ErrorEvent
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

import admin
import database as db
import games
import user
from config import BOT_TOKEN

START_TIME = time.monotonic()
RENDER_EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
WEBHOOK_PATH = "/webhook"

if not BOT_TOKEN:
    logging.warning("BOT_TOKEN is not set! Set BOT_TOKEN in environment variables.")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
dp.include_routers(admin.router, games.router, user.router)


@dp.error()
async def global_error_handler(event: ErrorEvent):
    logging.exception("Unhandled error in update %s: %s", event.update, event.exception)
    return True


async def health_check(_request: web.Request) -> web.Response:
    uptime_s = int(time.monotonic() - START_TIME)
    return web.Response(text=f"Bot is running (uptime: {uptime_s}s)")


async def health_json(_request: web.Request) -> web.Response:
    uptime_s = int(time.monotonic() - START_TIME)
    db_ok = await db.ping_db()
    return web.json_response(
        {
            "status": "ok",
            "mode": "webhook" if RENDER_EXTERNAL_URL else "polling",
            "uptime_seconds": uptime_s,
            "database": "connected" if db_ok else "unreachable",
        }
    )


async def setup_bot_commands() -> None:
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Botni ishga tushirish / Menyu"),
                BotCommand(command="cancel", description="Joriy amalni bekor qilish"),
            ]
        )
    except Exception as exc:
        logging.warning("Failed to set bot commands: %s", exc)


def _webhook_secret() -> str:
    return hashlib.sha256(BOT_TOKEN.encode("utf-8")).hexdigest()[:32]


async def run_webhook_mode() -> None:
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_json)

    secret = _webhook_secret()
    webhook_url = f"{RENDER_EXTERNAL_URL}{WEBHOOK_PATH}"

    async def on_startup(_bot: Bot) -> None:
        await setup_bot_commands()
        await _bot.set_webhook(
            webhook_url,
            secret_token=secret,
            drop_pending_updates=True,
        )
        logging.info("Webhook set to %s", webhook_url)

    dp.startup.register(on_startup)
    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=secret,
    ).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("Webhook server listening on port %s", port)

    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await bot.session.close()


async def run_polling_mode() -> None:
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_json)

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("HTTP health-check server listening on port %s", port)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await setup_bot_commands()
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
        )
    finally:
        await runner.cleanup()
        await bot.session.close()


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is required.")

    if RENDER_EXTERNAL_URL:
        await run_webhook_mode()
    else:
        await run_polling_mode()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    asyncio.run(main())
