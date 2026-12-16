"""Смоук-тест без сети: БД, тексты, клавиатуры."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "russia_cruck,don0s1k")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import keyboards, texts  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.database import Repo  # noqa: E402


def cfg(tmp: Path) -> Config:
    return Config(
        token="t",
        admins=frozenset(),
        admin_usernames=frozenset({"russia_cruck", "don0s1k"}),
        db_path=tmp,
        shop_name="click one",
        tagline="test",
        support="@russia_cruck",
        channel="",
        port=None,
        proxy=None,
        log_level="INFO",
    )


class FakeUser:
    def __init__(self, uid: int, username: str | None) -> None:
        self.id = uid
        self.username = username


async def main() -> None:
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    repo = Repo(tmp)
    await repo.connect()

    c = cfg(tmp)
    assert c.is_admin(FakeUser(1, "Russia_Cruck")) is True
    assert c.is_admin(FakeUser(2, "don0s1k")) is True
    assert c.is_admin(FakeUser(3, "rando")) is False
    print("admin by username: ok")

    cats = await repo.categories()
    assert len(cats) == 5
    counts = await repo.counts_by_category()
    items = await repo.products("pubg")
    p = items[0]
    assert p.photo_id == ""
    print("seeded, photo_id empty")

    # фото
    await repo.set_photo(p.id, "AgACAgIAAxkBAAIphoto")
    p = await repo.product(p.id)
    assert p.photo_id == "AgACAgIAAxkBAAIphoto"
    await repo.set_photo(p.id, "")
    assert (await repo.product(p.id)).photo_id == ""
    print("set/clear photo: ok")

    # создание с фото
    pid = await repo.add_product("fortnite", "Test", "d", 100, -1, "deliv", "FILEID")
    assert (await repo.product(pid)).photo_id == "FILEID"
    print("add_product with photo: ok")

    # заказы и покупатели
    await repo.touch_user(555, "buyer", "Покупатель")
    await repo.touch_user(556, None, "Аноним")
    oid = await repo.create_order(555, "buyer", p, "order:555:1:1")
    await repo.mark_paid(oid, "charge-1")
    await repo.create_order(556, None, p, "order:556:1:2")

    recent = await repo.orders_recent(10)
    assert len(recent) == 2, recent
    assert recent[0]["buyer_name"] is not None
    full = await repo.order_full(oid)
    assert full and full["buyer_username"] == "buyer"
    print("orders_recent/order_full: ok")

    buyers = await repo.buyers(10)
    assert len(buyers) == 2
    top = buyers[0]
    assert top["orders_count"] == 1 and top["spent"] == p.price_stars
    print("buyers: ok", {k: top[k] for k in ("id", "orders_count", "spent")})

    # клавиатуры
    assert keyboards.admin_menu().inline_keyboard
    kb = keyboards.admin_orders([(oid, "#1 test")])
    assert kb.inline_keyboard
    kb2 = keyboards.admin_order_card(oid, 555, "buyer")
    urls = [b.url for row in kb2.inline_keyboard for b in row if b.url]
    assert "https://t.me/buyer" in urls, urls
    kb3 = keyboards.admin_order_card(oid, 556, None)
    urls3 = [b.url for row in kb3.inline_keyboard for b in row if b.url]
    assert "tg://user?id=556" in urls3, urls3
    print("chat buttons: ok")

    assert keyboards.admin_buyers([(555, "buyer", "buyer")]).inline_keyboard
    assert keyboards.admin_buyer_card(555, "buyer").inline_keyboard
    assert keyboards.admin_product_card(p).inline_keyboard

    # тексты
    assert "#" in texts.admin_order_card(full)
    assert "Покупатели" in texts.admin_buyers_list(buyers)
    assert "Фото" in texts.product_admin_card(await repo.product(pid), "Fortnite")
    print("texts: ok")

    await repo.close()
    print("ALL OK")


asyncio.run(main())
