"""Тест токенов: курс, пополнение за звёзды, покупка за токены, выдача админом."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "russia_cruck,don0s1k")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import currency, keyboards, texts  # noqa: E402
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
    assert currency.TOKEN_RATE == 2
    assert currency.tokens_for_stars(1) == 2
    assert currency.tokens_for_stars(50) == 100
    assert currency.tokens_for_stars(0) == 0
    assert currency.stars_for_tokens(101) == 51
    assert currency.format_tokens(1000) == "1 000 🪙"
    assert currency.format_tokens(-40) == "-40 🪙"
    assert currency.format_tokens(0) == "0 🪙"

    assert currency.parse_positive_int("50") == 50
    assert currency.parse_positive_int(" 1 000 ") == 1000
    assert currency.parse_positive_int("0") is None
    assert currency.parse_positive_int("-5") is None
    assert currency.parse_positive_int("abc") is None

    assert currency.parse_signed_int("100") == 100
    assert currency.parse_signed_int("+100") == 100
    assert currency.parse_signed_int("-50") == -50
    assert currency.parse_signed_int("−50") == -50
    assert currency.parse_signed_int("0") is None
    assert currency.parse_signed_int("x") is None

    assert currency.shortfall(10, 25) == 15
    assert currency.shortfall(30, 25) == 0
    print("currency pure: ok")


async def check_db(tmp: Path) -> None:
    repo = Repo(tmp)
    await repo.connect()
    products = await repo.products(active_only=False)
    p = products[0]

    # авто-цена в токенах = звёзды * 2
    assert p.price_tokens == 0
    assert p.token_price == p.price_stars * currency.TOKEN_RATE
    await repo.set_token_price(p.id, 1234)
    p2 = await repo.product(p.id)
    assert p2.price_tokens == 1234 and p2.token_price == 1234
    await repo.set_token_price(p.id, 0)
    assert (await repo.product(p.id)).token_price == p.price_stars * currency.TOKEN_RATE
    print("token price: ok")

    uid = 888001
    assert await repo.balance_of(uid) == 0

    # админ начислил и списал
    assert await repo.add_tokens(uid, 500, "admin", "test grant") == 500
    assert await repo.balance_of(uid) == 500
    assert await repo.add_tokens(uid, -120, "admin", "test debit") == 380
    ledger = await repo.token_ledger(uid, 10)
    assert len(ledger) == 2 and ledger[0]["delta"] == -120
    print("admin grant/debit: ok")

    # покупка за токены: атомарное списание
    assert await repo.spend_tokens(uid, 100, "товар") is True
    assert await repo.balance_of(uid) == 280
    assert await repo.spend_tokens(uid, 999, "дорого") is False
    assert await repo.balance_of(uid) == 280
    assert await repo.spend_tokens(uid, 0, "ноль") is False
    print("spend atomic: ok")

    # пополнение за звёзды
    payload = f"topup:{uid}:50:1:abc"
    toid = await repo.create_token_order(uid, 100, 50, payload)
    t_order = await repo.token_order_by_payload(payload)
    assert t_order and t_order["id"] == toid and t_order["status"] == "pending"
    assert t_order["tokens"] == 100 and t_order["stars"] == 50
    assert await repo.mark_token_order_paid(toid, "charge-x") is True
    assert await repo.mark_token_order_paid(toid, "charge-x") is False  # не задваиваем
    assert await repo.balance_of(uid) == 280
    await repo.add_tokens(uid, 100, "topup", f"order #{toid}")
    assert await repo.balance_of(uid) == 380
    topups = await repo.token_topups(uid, 5)
    assert len(topups) == 1 and topups[0]["id"] == toid
    print("topup order: ok")

    # покупка товара за токены ложится в историю заказом на 0 ⭐
    price = p2.token_price
    order_id = await repo.log_token_purchase(
        uid, "buyer", p2, price, f"tokens:{uid}:{p2.id}:1:abc"
    )
    orders = await repo.orders_of(uid, 5)
    assert orders[0]["id"] == order_id
    assert orders[0]["status"] == "paid"
    assert int(orders[0]["amount"]) == 0
    assert int(orders[0]["tokens"]) == price
    assert orders[0]["charge_id"] == "tokens"
    hist = texts.history(orders)
    assert "🪙" in hist, hist
    full = await repo.order_full(order_id)
    assert "токены" in texts.admin_order_card(full), texts.admin_order_card(full)
    print("token purchase history: ok")

    # статистика и топ балансов
    stats = await repo.token_stats()
    assert stats["topup"] == 100 and stats["stars"] == 50
    assert stats["admin"] == 380
    assert stats["spent"] == 100
    assert stats["holders"] >= 1
    holders = await repo.token_holders(10)
    assert holders[0]["id"] == uid
    print("token stats: ok", stats)

    # клавиатуры
    cats = await repo.categories()
    counts = await repo.counts_by_category()
    main_labels = [
        b.text
        for row in keyboards.main_menu(cats, counts).inline_keyboard
        for b in row
    ]
    assert "🪙 Токены" in main_labels, main_labels
    assert any(
        b.callback_data == "wal"
        for row in keyboards.main_menu(cats, counts).inline_keyboard
        for b in row
    )
    p_buttons = [
        (b.text, b.callback_data)
        for row in keyboards.product_card(p2).inline_keyboard
        for b in row
    ]
    assert any(cb == f"tb:{p2.id}" for _, cb in p_buttons), p_buttons
    assert any(cb == f"b:{p2.id}" for _, cb in p_buttons)
    assert "🪙" in keyboards.product_card(p2).inline_keyboard[1][0].text

    admin_labels = [
        b.text for row in keyboards.admin_menu().inline_keyboard for b in row
    ]
    assert "🪙 Токены" in admin_labels, admin_labels
    buyer_btns = [
        b.callback_data
        for row in keyboards.admin_buyer_card(uid, "buyer").inline_keyboard
        for b in row
    ]
    assert f"adm:tok:{uid}" in buyer_btns
    prod_btns = [
        b.callback_data
        for row in keyboards.admin_product_card(p2).inline_keyboard
        for b in row
    ]
    assert f"adm:tprice:{p2.id}" in prod_btns

    wkb = keyboards.wallet_kb(380)
    wal_cbs = [b.callback_data for row in wkb.inline_keyboard for b in row]
    assert "wal:buy:50" in wal_cbs and "wal:custom" in wal_cbs and "wal" in wal_cbs
    assert keyboards.wallet_custom_kb().inline_keyboard
    assert keyboards.admin_tokens_kb([(uid, "🪙 buyer")]).inline_keyboard
    assert keyboards.admin_grant_cancel(uid).inline_keyboard
    print("keyboards: ok")

    # тексты
    c = cfg(tmp)
    assert "🪙 Баланс" in texts.main_menu(c, 380)
    assert "1 ⭐ = 2 🪙" in texts.main_menu(c)
    card = texts.product_card(p2)
    assert "🪙" in card and currency.format_tokens(p2.token_price) in card
    assert "380 🪙" in texts.profile("X", uid, 1, 10, 380)
    assert "На балансах" in texts.admin_panel(await repo.stats())
    wallet = texts.wallet_home(380, topups)
    assert "380 🪙" in wallet and "1 ⭐ = 2 🪙" in wallet
    assert "380 🪙" in texts.wallet_home(380, [])
    assert "50 → 100 🪙" in texts.wallet_ask_stars(0)
    assert "Токены" in texts.token_invoice_title(100)
    paid = texts.token_paid(toid, 50, 100, 380)
    assert "+100 🪙" in paid and "380 🪙" in paid
    notice = texts.token_purchase_notice(order_id, p2.title, 1234, 380)
    assert "1 234 🪙" in notice and "380 🪙" in notice
    deliv = texts.token_delivery(p2, order_id, c)
    assert p2.title in deliv and "токены" in deliv.lower()
    assert "Не хватает" in texts.tokens_not_enough(10, 25) and "15 🪙" in texts.tokens_not_enough(10, 25)
    assert "+200 🪙" in texts.tokens_granted(200, 580)
    assert "−40 🪙" in texts.tokens_granted(-40, 100)
    assert "На балансах" in texts.admin_tokens(stats, holders)
    assert "2 000 🪙" in texts.admin_tokens({"balance": 2000, "holders": 1}, [])
    assert "380 🪙" in texts.ask_grant_amount(uid, "buyer", 380)
    assert "Например: <code>100</code>" in texts.GRANT_BAD
    assert "начислено" in texts.grant_done("buyer", 100, 480)
    assert "списано" in texts.grant_done("buyer", -100, 280)
    ask_tp = texts.ask_token_price(p2.title, 0, 900)
    assert "авто" in ask_tp and "900 🪙" in ask_tp
    assert "своя" in texts.ask_token_price(p2.title, 1234, 900)
    assert "Цена в токенах" in texts.ask_token_price(p2.title, 0, 900)
    print("texts: ok")

    # миграция на живой базе: колонка price_tokens появляется, товары целы
    live = Path(__file__).resolve().parent.parent / "data" / "shop.db"
    if live.exists():
        copy = tmp.parent / "live_copy.db"
        shutil.copy(live, copy)
        r2 = Repo(copy)
        await r2.connect()
        items = await r2.products(active_only=False)
        assert len(items) >= 7, len(items)
        assert all(item.token_price == item.price_stars * currency.TOKEN_RATE for item in items)
        await r2.close()
        print("live db migration: ok")

    await repo.close()
    print("currency db: ok")


async def main() -> None:
    check_pure()
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    await check_db(tmp)
    print("CURRENCY OK")


asyncio.run(main())
