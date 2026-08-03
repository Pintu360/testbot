"""Entry point: bootstrap, dispatcher setup, and graceful shutdown."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode

from bot import __version__
from bot.config import get_settings
from bot.database import downloads as downloads_repo
from bot.database.session import Database
from bot.downloader.engine import DownloadEngine
from bot.handlers import register_handlers
from bot.middlewares.access import AccessMiddleware
from bot.middlewares.database import DatabaseMiddleware
from bot.middlewares.throttling import ThrottlingMiddleware
from bot.services.broadcast import BroadcastService
from bot.services.cleanup import CleanupService
from bot.services.download_service import DownloadService
from bot.services.health import HealthServer
from bot.services.link_cache import LinkCache
from bot.services.queue import DownloadQueue
from bot.services.stats import StatsService
from bot.services.uploader import Uploader
from bot.utils.files import CacheManager
from bot.utils.logger import setup_logging
from bot.utils.net import close_session

logger = logging.getLogger(__name__)


async def main() -> None:
    """Set up and run the bot until interrupted."""
    settings = get_settings()

    # --- Configuration checks ---
    settings.validate_runtime()
    settings.ensure_dirs()
    setup_logging(
        level=settings.log_level,
        log_file=settings.log_file,
        max_bytes=settings.log_max_bytes,
        backup_count=settings.log_backup_count,
    )
    logger.info("Media Downloader Bot v%s starting", __version__)

    # --- Database ---
    database = Database(settings)
    await database.connect()
    async with database.session() as session:
        await downloads_repo.reset_stale_jobs(session)

    # --- Bot & Dispatcher ---
    session: AiohttpSession | None = None
    if settings.telegram_api_url:
        # Local Bot API server: lifts the upload cap from 50 MB to 2 GB.
        # `is_local=True` makes aiogram read files from disk paths the
        # server returns instead of downloading them over HTTP.
        session = AiohttpSession(
            api=TelegramAPIServer.from_base(settings.telegram_api_url, is_local=True)
        )
        logger.info("Using local Bot API server at %s", settings.telegram_api_url)

    bot = Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()

    # Fetch bot username for caption watermark
    me = await bot.get_me()
    bot_username = me.username or ""

    # --- Services ---
    engine = DownloadEngine(settings)
    uploader = Uploader(bot, settings, bot_username)
    link_cache = LinkCache(
        ttl_minutes=settings.cache_ttl_minutes,
        max_entries=5000,
    )
    cache = CacheManager(settings)
    queue = DownloadQueue(
        max_size=settings.queue_max_size,
        worker_count=settings.worker_count,
    )
    download_service = DownloadService(bot, settings, database, engine, uploader)
    queue.set_handler(download_service.process)

    broadcast_service = BroadcastService(bot, database)
    stats_service = StatsService(
        database,
        queue,
        cache,
        rate_limit_free=settings.rate_limit_free,
        rate_limit_window_minutes=settings.rate_limit_window_minutes,
    )
    cleanup_service = CleanupService(settings, cache, link_cache)
    health_server = HealthServer(settings, database, queue, cache)

    # --- Middlewares (order matters: database → access → throttling) ---
    dispatcher.update.middleware(DatabaseMiddleware(database))
    dispatcher.update.middleware(AccessMiddleware(settings))
    dispatcher.update.middleware(ThrottlingMiddleware(rate=settings.throttle_seconds))

    # --- Dependency injection ---
    # Handlers receive these via kwargs; the dispatcher holds them globally.
    dispatcher["bot"] = bot
    dispatcher["settings"] = settings
    dispatcher["database"] = database
    dispatcher["engine"] = engine
    dispatcher["uploader"] = uploader
    dispatcher["link_cache"] = link_cache
    dispatcher["queue"] = queue
    dispatcher["broadcast_service"] = broadcast_service
    dispatcher["stats_service"] = stats_service

    # --- Handlers (includes the error handler) ---
    register_handlers(dispatcher)

    # --- Bot commands (shown in Telegram's menu) ---
    from aiogram.types import BotCommand, BotCommandScopeDefault

    commands = [
        BotCommand(command="start", description="Restart the bot"),
        BotCommand(command="help", description="How to use"),
        BotCommand(command="about", description="About this bot"),
        BotCommand(command="settings", description="Language and quality"),
        BotCommand(command="stats", description="Your statistics"),
        BotCommand(command="history", description="Recent downloads"),
        BotCommand(command="ping", description="Check bot health"),
    ]
    await bot.set_my_commands(commands, scope=BotCommandScopeDefault())
    logger.info("Bot commands registered")

    # --- Background services ---
    await queue.start()
    cleanup_service.start()
    await health_server.start()

    # --- Graceful shutdown ---
    # aiogram already traps SIGINT/SIGTERM and returns from start_polling(),
    # so shutdown lives in the `finally` block below rather than in a signal
    # callback.  loop.add_signal_handler() is avoided deliberately: it raises
    # NotImplementedError on Windows, and calling loop.stop() from a callback
    # would kill pending tasks mid-flight instead of letting them unwind.
    async def _shutdown() -> None:
        logger.info("Shutting down gracefully...")
        # Order matters: stop accepting work, drain, then close connections.
        await queue.stop()
        await cleanup_service.stop()
        await health_server.stop()
        engine.shutdown()
        await close_session()
        await database.disconnect()
        await bot.session.close()
        logger.info("Shutdown complete")

    # --- Polling loop ---
    try:
        logger.info("Starting polling (Ctrl+C to stop)")
        await dispatcher.start_polling(
            bot, allowed_updates=dispatcher.resolve_used_update_types()
        )
    finally:
        await _shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
