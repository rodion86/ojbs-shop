"""Конфигурация бота. Читается из окружения / .env один раз при старте."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _parse_ids(raw: str | None) -> frozenset[int]:
    if not raw or not raw.strip():
        return frozenset()
    out: set[int] = set()
    for chunk in raw.replace(";", ",").replace(" ", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            out.add(int(chunk))
        except ValueError as exc:
            raise SystemExit(
                f"ADMIN_IDS: {chunk!r} не число. Нужен числовой telegram id "
                f"(узнать: @userinfobot)."
            ) from exc
    return frozenset(out)


def _parse_usernames(raw: str | None) -> frozenset[str]:
    if not raw or not raw.strip():
        return frozenset()
    out: set[str] = set()
    for chunk in raw.replace(";", ",").replace(" ", ",").split(","):
        name = chunk.strip().lstrip("@").lower()
        if name:
            out.add(name)
    return frozenset(out)


@dataclass(frozen=True, slots=True)
class Config:
    token: str
    admins: frozenset[int]
    admin_usernames: frozenset[str]
    db_path: Path
    shop_name: str
    tagline: str
    support: str
    channel: str
    port: int | None
    proxy: str | None
    log_level: str
    # Админы, назначенные через панель. Живёт в памяти и подтягивается из базы
    # на старте и на каждом событии — чтобы панель открывалась без рестарта.
    extra_admins: set[int] = field(default_factory=set)

    def is_admin(self, user: Any) -> bool:
        """True, если юзер админ по id или по username."""
        if user is None:
            return False
        uid = getattr(user, "id", None)
        if uid in self.admins or uid in self.extra_admins:
            return True
        uname = (getattr(user, "username", None) or "").lower().lstrip("@")
        return bool(uname) and uname in self.admin_usernames


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or ":" not in token:
        raise SystemExit("BOT_TOKEN не задан или кривой. Возьми в @BotFather.")

    admins = _parse_ids(os.getenv("ADMIN_IDS"))
    admin_usernames = _parse_usernames(os.getenv("ADMIN_USERNAMES"))
    if not admins and not admin_usernames:
        raise SystemExit(
            "Нужен хотя бы один админ: ADMIN_IDS (числовой id) "
            "или ADMIN_USERNAMES (ник без @)."
        )

    port_raw = os.getenv("PORT", "").strip()
    port: int | None = None
    if port_raw:
        try:
            port = int(port_raw)
        except ValueError as exc:
            raise SystemExit(f"PORT={port_raw!r} не число.") from exc

    return Config(
        token=token,
        admins=admins,
        admin_usernames=admin_usernames,
        db_path=Path(os.getenv("DB_PATH", "data/shop.db")),
        shop_name=os.getenv("SHOP_NAME", "OJBS MARKET").strip(),
        tagline=os.getenv(
            "SHOP_TAGLINE",
            "Аккаунты и лицензии. Выдача сразу после оплаты звёздами.",
        ).strip(),
        support=os.getenv("SUPPORT_CONTACT", "").strip() or "не указан",
        channel=os.getenv("CHANNEL_URL", "").strip(),
        port=port,
        proxy=os.getenv("PROXY_URL", "").strip() or None,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
