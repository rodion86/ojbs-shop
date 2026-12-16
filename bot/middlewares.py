"""Отметка активности: кто сейчас в боте.

Telegram не отдаёт «онлайн» — бот видит только действия внутри себя.
Пишем last_seen на каждое сообщение и нажатие, но не чаще раза в 60 секунд
на человека, чтобы не гонять запись в SQLite на каждый тап.

Заодно синхронизируем кэш админов: роль, выданная через панель, должна
работать сразу, без перезапуска бота.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from bot.config import Config
from bot.database import Repo

PING_INTERVAL = 60.0
MAX_TRACKED = 5000

log = logging.getLogger(__name__)


class ActivityMiddleware(BaseMiddleware):
    def __init__(self, repo: Repo, cfg: Config) -> None:
        self._repo = repo
        self._cfg = cfg
        self._last: dict[int, float] = {}

    def _should_ping(self, user_id: int) -> bool:
        now = time.monotonic()
        prev = self._last.get(user_id)
        if prev is not None and now - prev < PING_INTERVAL:
            return False
        self._last[user_id] = now
        if len(self._last) > MAX_TRACKED:
            cutoff = now - PING_INTERVAL
            self._last = {uid: ts for uid, ts in self._last.items() if ts > cutoff}
        return True

    async def _sync_role(self, user_id: int, username: str | None) -> None:
        role = await self._repo.role_of(user_id, username)
        known = self._cfg.is_admin(_Shell(user_id))
        if role == "admin" and not known:
            self._cfg.extra_admins.add(user_id)
            log.info("админ из базы подключён: %s", user_id)
        elif role != "admin" and user_id in self._cfg.extra_admins:
            self._cfg.extra_admins.discard(user_id)
            log.info("админ из базы отключён: %s", user_id)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is not None and not user.is_bot and self._should_ping(user.id):
            try:
                await self._repo.ping(user.id, user.username, user.first_name)
                await self._sync_role(user.id, user.username)
            except Exception:  # noqa: BLE001 - активность не должна ронять хендлер
                pass
        return await handler(event, data)


class _Shell:
    """Минимальная заглушка, чтобы переиспользовать Config.is_admin по id."""

    __slots__ = ("id",)

    def __init__(self, user_id: int) -> None:
        self.id = user_id
