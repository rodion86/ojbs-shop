"""Интерактивная настройка: спросит токен и id, проверит связь, запишет .env.

Запуск:  python tools/quickstart.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    return raw or default


async def verify(token: str, proxy: str | None) -> str | None:
    from aiogram import Bot
    from aiogram.client.session.aiohttp import AiohttpSession
    from aiogram.exceptions import TelegramUnauthorizedError

    session = AiohttpSession(proxy=proxy, timeout=20)
    bot = Bot(token, session=session)
    try:
        me = await bot.get_me()
        return f"@{me.username} (id {me.id})"
    except TelegramUnauthorizedError:
        return None
    finally:
        await bot.session.close()


def write_env(values: dict[str, str]) -> None:
    lines = [
        "# Сгенерировано quickstart.py",
        *[f"{k}={v}" for k, v in values.items()],
        "",
    ]
    ENV.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    print("=== OJBS shop bot — быстрая настройка ===\n")
    print("1) Открой @BotFather в Telegram")
    print("2) /newbot -> имя -> username")
    print("3) Скопируй токен вида 123456789:AA...\n")

    token = ask("BOT_TOKEN")
    if ":" not in token:
        print("Токен выглядит криво. Нужен формат 123456789:AA...")
        sys.exit(1)

    admin = ask("ADMIN_IDS (твой числовой id, узнать у @userinfobot)")
    if not admin.lstrip("-").isdigit():
        print("ADMIN_IDS должен быть числом.")
        sys.exit(1)

    proxy = ask("PROXY_URL (Enter = без прокси)", "")
    shop = ask("SHOP_NAME", "OJBS MARKET")
    support = ask("SUPPORT_CONTACT", "@your_support")

    print("\nПроверяю токен…")
    who = asyncio.run(verify(token, proxy or None))
    if who is None:
        print("Telegram отклонил токен. Проверь в @BotFather.")
        sys.exit(2)
    print(f"ОК, бот {who}")

    write_env(
        {
            "BOT_TOKEN": token,
            "ADMIN_IDS": admin,
            "SHOP_NAME": shop,
            "SHOP_TAGLINE": "Аккаунты и лицензии. Моментальная выдача в звёздах.",
            "SUPPORT_CONTACT": support,
            "CHANNEL_URL": "",
            "DB_PATH": "data/shop.db",
            "LOG_LEVEL": "INFO",
            **({"PROXY_URL": proxy} if proxy else {}),
        }
    )
    print(f"\nЗаписано в {ENV}")
    print("Запуск:  python run.py")
    print("Проверка в телеге: /start, потом /admin")


if __name__ == "__main__":
    main()
