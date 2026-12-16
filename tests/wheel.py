"""Тест барабана: шансы, тиры, анимация, кулдаун, призы, клавиатуры."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "russia_cruck,don0s1k")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import keyboards, texts, wheel  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.database import Repo  # noqa: E402


def cfg(tmp: Path) -> Config:
    return Config(
        token="t",
        admins=frozenset(),
        admin_usernames=frozenset({"russia_cruck"}),
        db_path=tmp,
        shop_name="click one",
        tagline="test",
        support="@russia_cruck",
        channel="",
        port=None,
        proxy=None,
        log_level="INFO",
    )


def check_pure() -> None:
    # тир: чем меньше шанс, тем круче
    assert wheel.tier_of(2.99) == "jackpot"
    assert wheel.tier_of(3.0) == "epic"
    assert wheel.tier_of(9.99) == "epic"
    assert wheel.tier_of(10.0) == "rare"
    assert wheel.tier_of(24.99) == "rare"
    assert wheel.tier_of(25.0) == "uncommon"
    assert wheel.tier_of(49.99) == "uncommon"
    assert wheel.tier_of(50.0) == "common"
    assert wheel.tier_of(100.0) == "common"

    # анимация: меньше шанс -> больше кадров и медленнее финал
    counts = [len(wheel.animation("💎", c)[1]) for c in (60, 30, 15, 5, 1)]
    assert counts == sorted(counts), counts
    assert len(set(counts)) == len(counts), counts
    tier, frames = wheel.animation("💎", 1.0)
    assert tier == "jackpot"
    assert "ДЖЕКПОТ" not in frames[-1][0]  # бейдж только в финале результата
    assert "замедляется" in frames[-1][0]
    tier2, frames2 = wheel.animation("🎁", 80.0)
    assert tier2 == "common"
    assert len(frames2) < len(frames)

    # взвешенный выбор
    prizes = [{"id": 1, "chance": 90.0}, {"id": 2, "chance": 10.0}]
    assert wheel.choose_prize(prizes, 0.0)["id"] == 1
    assert wheel.choose_prize(prizes, 0.899)["id"] == 1
    assert wheel.choose_prize(prizes, 0.9)["id"] == 2
    assert wheel.choose_prize(prizes, 0.999999)["id"] == 2
    assert wheel.choose_prize([]) is None
    assert wheel.choose_prize([{"id": 1, "chance": 0}]) is None
    picks = Counter(wheel.choose_prize(prizes)["id"] for _ in range(20000))
    share = picks[1] / 20000
    assert 0.87 < share < 0.93, share

    assert wheel.effective_chance(30, 120) == 25.0
    assert wheel.effective_chance(30, 0) == 0.0

    # кулдаун
    assert wheel.cooldown_left(None) == 0
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    recent = (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    old = (now - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S")
    assert wheel.cooldown_left(recent, now) == 23 * 3600
    assert wheel.cooldown_left(old, now) == 0
    assert wheel.cooldown_left("мусор", now) == 0
    assert wheel.format_left(90061) == "25 ч 01 мин"
    assert wheel.format_left(61) == "1 мин"
    assert wheel.format_left(5) == "5 сек"
    assert wheel.format_left(3661, precise=True) == "1 ч 01 мин 01 сек"

    # проценты
    assert wheel.parse_chance("2,5") == 2.5
    assert wheel.parse_chance("2.5%") == 2.5
    assert wheel.parse_chance("0.01") == 0.01
    assert wheel.parse_chance("100") == 100.0
    assert wheel.parse_chance("0") is None
    assert wheel.parse_chance("101") is None
    assert wheel.parse_chance("-3") is None
    assert wheel.parse_chance("abc") is None
    assert wheel.format_percent(2.5) == "2.5%"
    assert wheel.format_percent(10.0) == "10%"
    print("chances/tiers/animation: ok")


async def check_db(tmp: Path) -> None:
    repo = Repo(tmp)
    await repo.connect()
    products = await repo.products(active_only=False)
    p1, p2 = products[0], products[1]

    first = await repo.add_wheel_prize(p1.id, 60)
    second = await repo.add_wheel_prize(p2.id, 40)
    prizes = await repo.wheel_prizes()
    assert len(prizes) == 2, prizes
    assert prizes[0]["title"] == p1.title
    assert prizes[0]["emoji"]

    # повторная привязка того же товара обновляет процент, не плодит дубль
    again = await repo.add_wheel_prize(p1.id, 75)
    assert again == first
    prizes = await repo.wheel_prizes()
    assert len(prizes) == 2
    assert float(prizes[0]["chance"]) == 75.0

    await repo.set_wheel_chance(first, 2.5)
    assert float((await repo.wheel_prize(first))["chance"]) == 2.5

    assert await repo.toggle_wheel_prize(second) == 0
    assert int((await repo.wheel_prize(second))["active"]) == 0
    assert await repo.toggle_wheel_prize(second) == 1

    # кулдаун и лог прокрутов
    user_id = 777001
    assert await repo.last_wheel_spin(user_id) is None
    assert wheel.cooldown_left(await repo.last_wheel_spin(user_id)) == 0
    await repo.log_wheel_spin(user_id, first, p1.id, p1.title, 2.5)
    last = await repo.last_wheel_spin(user_id)
    assert last is not None
    assert wheel.cooldown_left(last) > 23 * 3600
    wins = await repo.wheel_wins(5)
    assert wins and wins[0]["user_id"] == user_id

    # приз попадает в историю как оплаченный заказ на 0 звёзд
    order_id = await repo.log_wheel_order(
        user_id, "winner", p1, "wheel:777001:1:1:abc"
    )
    orders = await repo.orders_of(user_id, 5)
    assert orders[0]["id"] == order_id
    assert orders[0]["status"] == "paid"
    assert int(orders[0]["amount"]) == 0
    assert "бонус" in texts.history(orders)

    # удаление товара убирает и приз
    await repo.delete_product(p2.id)
    left = await repo.wheel_prizes()
    assert len(left) == 1 and int(left[0]["product_id"]) == p1.id

    # клавиатуры и тексты на живых данных
    cats = await repo.categories()
    counts = await repo.counts_by_category()
    labels = [
        b.text
        for row in keyboards.main_menu(cats, counts).inline_keyboard
        for b in row
    ]
    assert "🎁 Бонус-барабан" in labels, labels
    admin_labels = [
        b.text for row in keyboards.admin_menu().inline_keyboard for b in row
    ]
    assert "🎁 Барабан" in admin_labels, admin_labels
    assert any(
        b.callback_data == "adm:wheel"
        for row in keyboards.admin_menu().inline_keyboard
        for b in row
    )

    assert keyboards.wheel_kb(True).inline_keyboard
    cooldown_kb = keyboards.wheel_kb(False, "23 ч 00 мин")
    cooldown_labels = [b.text for row in cooldown_kb.inline_keyboard for b in row]
    assert any("23 ч 00 мин" in t for t in cooldown_labels)
    assert keyboards.wheel_result_kb().inline_keyboard

    prize = await repo.wheel_prize(first)
    assert keyboards.admin_wheel_kb([prize]).inline_keyboard
    assert keyboards.admin_wheel_card(prize).inline_keyboard
    assert keyboards.wheel_delete_confirm(first).inline_keyboard
    assert keyboards.admin_wheel_pick([p1], {p1.id}).inline_keyboard

    shared = [
        dict(p, share=wheel.effective_chance(float(p["chance"]), 100.0))
        for p in [prize]
    ]
    home = texts.wheel_home(shared, 0)
    assert "2.5%" in home and "джекпот" in home.lower(), home
    assert "пустой" in texts.wheel_home([], 0)
    assert "Следующий прокрут" in texts.wheel_home(shared, 90)

    total = sum(float(p["chance"]) for p in [prize])
    admin_text = texts.wheel_admin([prize])
    assert "сумма шансов" in admin_text and "Анимация" in texts.wheel_admin_card(prize, total)
    result = texts.wheel_result(p1, order_id, "jackpot", 2.5)
    assert "ДЖЕКПОТ" in result and "2.5%" in result
    delivery = texts.wheel_delivery(p1, order_id, cfg(tmp))
    assert p1.delivery[:20] in delivery or "Администратор" in delivery
    assert "0.01" in texts.wheel_ask_chance(p1.title, 2.5)

    # без призов экран всё равно рендерится
    await repo.delete_wheel_prize(first)
    assert await repo.wheel_prizes() == []
    assert "пустой" in texts.wheel_home([], 0)

    await repo.close()
    print("wheel db/cooldown/prizes: ok")


async def main() -> None:
    check_pure()
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    await check_db(tmp)
    print("WHEEL OK")


asyncio.run(main())
