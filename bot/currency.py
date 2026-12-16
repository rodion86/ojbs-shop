"""Внутренняя валюта — токены 🪙. Курс фиксированный: 1 ⭐ = 2 🪙.

Здесь только чистые функции: курс, разбор сумм, формат, пакеты пополнения.
Их гоняют тесты без сети и без Telegram.
"""

from __future__ import annotations

import math

TOKEN_RATE = 2
TOKEN_ICON = "🪙"

# Пакеты пополнения в звёздах. Токенов будет stars * TOKEN_RATE.
PACKS: tuple[int, ...] = (25, 50, 100, 250, 500, 1000)

MIN_TOPUP_STARS = 1
MAX_TOPUP_STARS = 10000
MAX_GRANT_TOKENS = 1_000_000


def tokens_for_stars(stars: int) -> int:
    return max(0, int(stars)) * TOKEN_RATE


def stars_for_tokens(tokens: int) -> int:
    """Сколько звёзд стоит сумма токенов (для справки, округление вверх)."""
    return int(math.ceil(max(0, int(tokens)) / TOKEN_RATE))


def format_tokens(amount: int) -> str:
    value = int(amount)
    sign = "-" if value < 0 else ""
    grouped = f"{abs(value):,}".replace(",", " ")
    return f"{sign}{grouped} {TOKEN_ICON}"


def parse_positive_int(raw: str) -> int | None:
    text = (raw or "").strip().replace(" ", "").replace("_", "")
    if not text or not text.isdigit():
        return None
    value = int(text)
    return value if value > 0 else None


def parse_signed_int(raw: str) -> int | None:
    """'100', '+100', '-50' и минус-тире из телефона. Ноль не принимаем."""
    text = (raw or "").strip().replace(" ", "").replace("−", "-")
    if not text:
        return None
    sign = 1
    if text[0] in "+-":
        sign = -1 if text[0] == "-" else 1
        text = text[1:]
    if not text.isdigit():
        return None
    value = sign * int(text)
    return value if value != 0 else None


def shortfall(balance: int, price: int) -> int:
    """Сколько токенов не хватает. 0 — хватает."""
    return max(0, int(price) - max(0, int(balance)))
