"""Механика конкурса: приз 1000 🪙, случайный победитель, кадры анимации.

Всё здесь чистые функции — тесты гоняют их без сети и без Telegram.
Победитель выбирается криптостойким SystemRandom, чтобы исход не зависел
от времени, seed'а или порядка нажатий.
"""

from __future__ import annotations

import random
from typing import TypeVar

T = TypeVar("T")

DEFAULT_PRIZE_TOKENS = 1000
MIN_PRIZE_TOKENS = 1
MAX_PRIZE_TOKENS = 1_000_000

# Кадры анимации: (эмодзи, подпись, задержка перед следующим кадром, сек).
JOIN_STEPS: tuple[tuple[str, str, float], ...] = (
    ("🎟", "Печатаем твой билет", 0.18),
    ("✨", "Билет летит в барабан", 0.22),
    ("🎊", "Регистрируем в розыгрыше", 0.24),
    ("🎉", "Ты в игре!", 0.20),
)

DRAW_STEPS: tuple[tuple[str, str, float], ...] = (
    ("🎲", "Крутим барабан участников", 0.22),
    ("🎟", "Перемешиваем билеты", 0.26),
    ("🎯", "Ищем счастливчика", 0.30),
    ("🍀", "Судьба выбирает", 0.34),
    ("⭐", "Почти готово", 0.38),
    ("🔥", "Барабан замедляется", 0.44),
    ("💫", "Ещё мгновение", 0.50),
    ("🎆", "Победитель определён!", 0.30),
)

JOIN_NOISE = (
    "баксов",
    "бакса",
    "бакс",
    "$",
    "токенов",
    "токена",
    "токены",
    "токен",
    "🪙",
    " ",
    "\u00a0",
    "_",
    ",",
    ".",
)


def parse_prize_tokens(raw: str) -> int | None:
    """Целое число токенов приза из текста: '1000', '1 000 🪙', '1000 баксов'."""
    text = (raw or "").strip().lower()
    for noise in JOIN_NOISE:
        text = text.replace(noise, "")
    if not text or not text.isdigit():
        return None
    value = int(text)
    if value < MIN_PRIZE_TOKENS or value > MAX_PRIZE_TOKENS:
        return None
    return value


def pick_winner(participants: list[T], rng: random.Random | None = None) -> T | None:
    """Случайный победитель из списка участников. Пусто — None."""
    pool = [p for p in participants if p is not None]
    if not pool:
        return None
    r = rng if rng is not None else random.SystemRandom()
    return r.choice(pool)


def display_name(username: str | None, first_name: str | None, user_id: int) -> str:
    """Как показать участника: имя + @ник, иначе id."""
    name = (first_name or "").strip()
    uname = (username or "").strip().lstrip("@")
    if name and uname:
        return f"{name} (@{uname})"
    if name:
        return name
    if uname:
        return f"@{uname}"
    return f"id {user_id}"


def contest_mention(username: str | None, first_name: str | None, user_id: int) -> str:
    """HTML-строка для объявления победителя с ссылкой на профиль."""
    uname = (username or "").strip().lstrip("@")
    raw_name = (first_name or "").strip() or (f"@{uname}" if uname else f"id {int(user_id)}")
    name = escape(raw_name)
    if uname:
        return f'<a href="https://t.me/{escape(uname)}">{name}</a> · @{escape(uname)}'
    return f'<a href="tg://user?id={int(user_id)}">{name}</a>'


def escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def progress_bar(done: int, total: int, width: int = 10) -> str:
    """Текстовая полоска прогресса для кадров анимации."""
    width = max(1, min(20, int(width)))
    total = max(0, int(total))
    if total <= 0:
        return "▱" * width
    filled = round(width * max(0, min(int(done), total)) / total)
    return "▰" * filled + "▱" * (width - filled)
