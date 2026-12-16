"""Роли: владелец из конфига плюс назначенные через панель.

Владелец всегда админ — он прописан в ADMIN_IDS / ADMIN_USERNAMES.
Остальные получают роль в таблице staff: admin видит всю панель,
support — только обращения.
"""

from __future__ import annotations

from typing import Any

from bot.config import Config
from bot.database import Repo

ADMIN = "admin"
SUPPORT = "support"
SELLER = "seller"


async def role_of(cfg: Config, repo: Repo, user: Any) -> str | None:
    if user is None:
        return None
    if cfg.is_admin(user):
        return ADMIN
    return await repo.role_of(int(getattr(user, "id", 0)), getattr(user, "username", None))


async def can_support(cfg: Config, repo: Repo, user: Any) -> bool:
    return await role_of(cfg, repo, user) in {ADMIN, SUPPORT}


async def can_sell(cfg: Config, repo: Repo, user: Any) -> bool:
    """Продавец или админ: у обоих есть доступ к своим товарам."""
    return await role_of(cfg, repo, user) in {ADMIN, SELLER}


async def can_admin(cfg: Config, repo: Repo, user: Any) -> bool:
    return await role_of(cfg, repo, user) == ADMIN


async def bind_owner(cfg: Config, repo: Repo, user: Any) -> None:
    """Владельца из конфига заводим в staff, иначе уведомления некому слать."""
    if user is None or not cfg.is_admin(user):
        return
    user_id = int(getattr(user, "id", 0)) or None
    username = getattr(user, "username", None)
    if user_id is None and not username:
        return
    existing = await repo.role_of(user_id or 0, username)
    if existing == ADMIN:
        return
    await repo.set_role(user_id=user_id, username=username, role=ADMIN, added_by=None)
