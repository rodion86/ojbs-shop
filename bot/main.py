"""Точка сборки: Bot, Dispatcher, роутеры, health-сервер, polling."""

from __future__ import annotations

import asyncio
import logging
import os
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault

from bot import db_sync
from bot.config import Config, load_config
from bot.database import Repo
from bot.handlers import admin, contest, payments, seller, support, user, wallet, wheel
from bot.middlewares import ActivityMiddleware
from bot import registration

log = logging.getLogger("ojbs")


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)


async def _health_server(port: int) -> asyncio.Task[None]:
    from aiohttp import web

    app = web.Application()

    async def ok(_: web.Request) -> web.Response:
        return web.json_response({"status": "ok", "service": "ojbs-shop-bot"})

    async def root(_: web.Request) -> web.Response:
        return web.Response(text="OJBS shop bot is running", content_type="text/plain")

    app.router.add_get("/", root)
    app.router.add_get("/health", ok)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("health-сервер на :%s", port)

    async def _wait_forever() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()

    return asyncio.create_task(_wait_forever())


async def _set_commands(bot: Bot) -> None:
    # /panel намеренно не публикуется: панель открывается кнопкой в меню.
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Каталог и меню"),
            BotCommand(command="menu", description="Главное меню"),
            BotCommand(command="bonus", description="Ежедневный барабан"),
            BotCommand(command="contest", description="Конкурс на 1000 🪙"),
            BotCommand(command="tokens", description="Токены и баланс"),
            BotCommand(command="id", description="Мои данные"),
            BotCommand(command="cancel", description="Отменить ввод"),
        ],
        scope=BotCommandScopeDefault(),
    )


async def run() -> None:
    cfg: Config = load_config()
    setup_logging(cfg.log_level)

    repo = Repo(cfg.db_path)
    await repo.connect()
    log.info("база готова: %s", cfg.db_path)

    # Админы, выданные через панель, должны работать сразу после рестарта.
    for uid in await repo.staff_ids(("admin",)):
        cfg.extra_admins.add(uid)
    if cfg.extra_admins:
        log.info("админов из базы: %s", len(cfg.extra_admins))

    session = AiohttpSession(proxy=cfg.proxy, timeout=30)
    bot = Bot(cfg.token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    activity = ActivityMiddleware(repo, cfg)
    dp.message.outer_middleware(activity)
    dp.callback_query.outer_middleware(activity)

    # Регистрация по номеру стоит до всех: без номера в магазин не пускаем.
    gate = registration.RegistrationMiddleware(cfg, repo)
    dp.message.outer_middleware(gate)
    dp.callback_query.outer_middleware(gate)

    dp.include_router(registration.router)
    dp.include_router(admin.router)
    dp.include_router(seller.router)
    dp.include_router(support.router)
    dp.include_router(payments.router)
    dp.include_router(wallet.router)
    dp.include_router(wheel.router)
    dp.include_router(contest.router)
    dp.include_router(user.router)

    health_task: asyncio.Task[None] | None = None
    if cfg.port:
        try:
            health_task = await _health_server(cfg.port)
        except OSError as exc:
            log.warning("не смог поднять health-сервер на :%s — %s", cfg.port, exc)

    try:
        me = await bot.get_me()
    except TelegramUnauthorizedError:
        log.error("BOT_TOKEN отклонён Telegram. Проверь токен в @BotFather.")
        if health_task is not None:
            health_task.cancel()
        await bot.session.close()
        await repo.close()
        raise SystemExit(1)
    except TelegramNetworkError as exc:
        log.error("нет связи с api.telegram.org: %s", exc)
        if health_task is not None:
            health_task.cancel()
        await bot.session.close()
        await repo.close()
        raise SystemExit(2)

    log.info("вошёл как @%s (%s)", me.username, me.id)

    sync_task = db_sync.start(repo, cfg.db_path)

    runtime = int(os.getenv("RUN_FOR_SECONDS", "0") or 0)
    if runtime > 0:
        async def _stop_after() -> None:
            await asyncio.sleep(runtime)
            log.info("лимит времени %sс — останавливаю polling", runtime)
            await dp.stop_polling()

        asyncio.create_task(_stop_after())

    try:
        await _set_commands(bot)
        await dp.start_polling(
            bot,
            cfg=cfg,
            repo=repo,
            allowed_updates=dp.resolve_used_update_types(),
        )
    finally:
        if health_task is not None:
            health_task.cancel()
        if sync_task is not None:
            sync_task.cancel()
            # последний снимок перед выходом — база не должна ждать следующего рана
            try:
                log.info("финальный снимок базы: %s", await db_sync.snapshot(repo, cfg.db_path))
            except Exception as exc:  # noqa: BLE001
                log.warning("финальный снимок не прошёл: %s", exc)
        await bot.session.close()
        await repo.close()
        log.info("остановлено")


def main() -> None:
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    main()
