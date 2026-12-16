"""Механика ежедневного барабана: шансы, выбор приза, анимация.

Чем меньше шанс приза — тем длиннее и богаче анимация вращения.
Всё здесь чистые функции: их гоняют тесты без сети и без Telegram.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

COOLDOWN = timedelta(hours=24)

# Порог шанса (в процентах) сверху вниз: меньше шанс — круче тир.
TIERS: dict[str, dict[str, object]] = {
    "common": {
        "frames": 4,
        "delay": 0.30,
        "deco": "",
        "title": "Обычный приз",
        "badge": "🎁 <b>Твой приз!</b>",
    },
    "uncommon": {
        "frames": 6,
        "delay": 0.36,
        "deco": "✨",
        "title": "Хороший приз",
        "badge": "🎉 <b>Отличный приз!</b>",
    },
    "rare": {
        "frames": 8,
        "delay": 0.42,
        "deco": "✨⭐",
        "title": "Редкий приз",
        "badge": "⭐ <b>Редкая удача!</b> ⭐",
    },
    "epic": {
        "frames": 11,
        "delay": 0.48,
        "deco": "🔥✨💫",
        "title": "Эпический приз",
        "badge": "🔥 <b>ЭПИЧЕСКИЙ ПРИЗ!</b> 🔥",
    },
    "jackpot": {
        "frames": 14,
        "delay": 0.55,
        "deco": "🎆✨💎💫🎇",
        "title": "💎 Джекпот",
        "badge": "💎🎆 <b>ДЖЕКПОТ!</b> 🎇💎",
    },
}

REEL = ("🍒", "💎", "🍋", "7️⃣", "⭐", "🔔", "🎁", "🍀", "🎯", "💫")


def tier_of(chance: float) -> str:
    """Тир приза по его реальному шансу в процентах."""
    if chance < 3.0:
        return "jackpot"
    if chance < 10.0:
        return "epic"
    if chance < 25.0:
        return "rare"
    if chance < 50.0:
        return "uncommon"
    return "common"


def effective_chance(chance: float, total: float) -> float:
    if total <= 0:
        return 0.0
    return float(chance) / float(total) * 100.0


def choose_prize(
    prizes: list[dict[str, object]], roll: float | None = None
) -> dict[str, object] | None:
    """Взвешенный выбор по полю chance. roll ∈ [0, 1) — для тестов."""
    pool = [
        (p, float(p.get("chance") or 0))
        for p in prizes
        if float(p.get("chance") or 0) > 0
    ]
    total = sum(weight for _, weight in pool)
    if total <= 0:
        return None
    point = (random.random() if roll is None else max(0.0, min(0.999999, roll))) * total
    acc = 0.0
    for prize, weight in pool:
        acc += weight
        if point < acc:
            return prize
    return pool[-1][0]


def animation(emoji: str, chance: float) -> tuple[str, list[tuple[str, float]]]:
    """Кадры вращения: (тир, [(текст кадра, задержка в секундах)]).

    Чем меньше процент — тем больше кадров, больше декора и пауза в конце.
    """
    tier = tier_of(chance)
    cfg = TIERS[tier]
    deco = str(cfg["deco"])
    count = int(cfg["frames"])
    base_delay = float(cfg["delay"])
    frames: list[tuple[str, float]] = []
    for i in range(count):
        a = REEL[(i * 3 + 1) % len(REEL)]
        b = REEL[(i * 3 + 2) % len(REEL)]
        c = REEL[(i * 3 + 3) % len(REEL)]
        if i == count - 1:
            b = emoji or "🎁"
        delay = base_delay + (0.05 * i if i > count // 2 else 0.0)
        lines = ["🎰 <b>Барабан крутится…</b>"]
        if deco:
            lines.append(deco)
        lines.append(f"\n{a} ┃ <b>{b}</b> ┃ {c}\n     ⬆️")
        if tier in ("epic", "jackpot") and i >= count - 2:
            lines.append("\n<i>Барабан замедляется…</i>")
        frames.append(("\n".join(lines), round(delay, 2)))
    return tier, frames


def cooldown_left(last_spun: str | None, now: datetime | None = None) -> int:
    """Сколько секунд ждать до следующего прокрута. 0 — можно крутить."""
    if not last_spun:
        return 0
    try:
        last = datetime.strptime(str(last_spun)[:19], "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return 0
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    left = (last + COOLDOWN - current).total_seconds()
    return max(0, math.ceil(left))


def format_left(seconds: int, *, precise: bool = False) -> str:
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        if precise:
            return f"{hours} ч {minutes:02d} мин {secs:02d} сек"
        return f"{hours} ч {minutes:02d} мин"
    if minutes:
        if precise:
            return f"{minutes} мин {secs:02d} сек"
        return f"{minutes} мин"
    return f"{secs} сек"


def parse_chance(raw: str) -> float | None:
    """Процент из текста: '2,5' / '2.5' / '10'. Допуск 0.01..100."""
    text = raw.strip().replace("%", "").replace(",", ".")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value) or value <= 0 or value > 100:
        return None
    return round(value, 2)


def format_percent(value: float) -> str:
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return f"{text}%"
