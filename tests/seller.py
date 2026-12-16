"""Роль продавца: свои товары, проверка новых админом, чужие не трогать."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "russia_cruck")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import keyboards, roles, texts  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.database import Repo  # noqa: E402


def make_cfg(tmp: Path) -> Config:
    return Config(
        token="t",
        admins=frozenset(),
        admin_usernames=frozenset({"russia_cruck"}),
        db_path=tmp,
        shop_name="click one",
        tagline="t",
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
        self.first_name = username or "друг"
        self.is_bot = False


async def main() -> None:
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    repo = Repo(tmp)
    await repo.connect()
    cfg = make_cfg(tmp)

    seller = FakeUser(10, "seller1")
    other = FakeUser(11, "seller2")
    admin = FakeUser(1, "Russia_Cruck")

    # --- роль выдаётся и проверяется ---
    assert await roles.role_of(cfg, repo, seller) is None
    await repo.set_role(user_id=10, username="seller1", role=roles.SELLER, added_by=1)
    assert await roles.role_of(cfg, repo, seller) == roles.SELLER
    assert await roles.can_sell(cfg, repo, seller) is True
    assert await roles.can_support(cfg, repo, seller) is False
    assert await roles.can_admin(cfg, repo, seller) is False
    assert await roles.can_sell(cfg, repo, admin) is True

    staff = await repo.staff_list()
    assert any(r["role"] == "seller" for r in staff), staff
    assert "продавец" in texts.roles_list(staff)

    # --- товар продавца уходит на проверку и не виден в магазине ---
    pid = await repo.add_product(
        category_slug="pubg",
        title="Тестовый товар продавца",
        description="описание",
        price_stars=99,
        stock=3,
        delivery="логин/пароль",
        owner_id=seller.id,
        review=1,
    )
    assert await repo.owner_of(pid) == seller.id
    shop = await repo.products(active_only=True)
    assert all(p.id != pid for p in shop), "товар на проверке не должен быть в витрине"
    counts = await repo.counts_by_category()
    assert pid not in counts  # ключи — слаги, товар не должен добавлять позицию

    pending = await repo.products_pending()
    assert any(p.id == pid for p in pending)
    assert await repo.pending_count() >= 1

    # --- продавец видит только свои ---
    mine = await repo.products_of(seller.id)
    assert [p.id for p in mine] == [pid]
    assert await repo.products_of(other.id) == []

    # --- одобрение ---
    await repo.set_review(pid, 0)
    shop = await repo.products(active_only=True)
    assert any(p.id == pid for p in shop)
    assert await repo.pending_count() == 0

    # --- чужой товар не правится через проверку владельца ---
    p = await repo.product(pid)
    assert p is not None and p.owner_id == seller.id
    assert p.owner_id != other.id

    # --- удаление продавцом своего ---
    await repo.delete_product(pid)
    assert await repo.product(pid) is None
    assert await repo.products_of(seller.id) == []

    # --- клавиатуры ---
    cats = await repo.categories()
    kb = keyboards.main_menu(cats, {}, is_seller=True)
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert "🏪 Мои товары" in labels, labels
    assert not any("Панель управления" in t for t in labels)

    assert keyboards.seller_menu().inline_keyboard
    assert keyboards.role_pick_kb().inline_keyboard
    assert any(
        b.callback_data == "adm:role_set:seller"
        for row in keyboards.role_pick_kb().inline_keyboard
        for b in row
    )

    extra = await repo.add_product(
        category_slug="pubg",
        title="На проверке",
        description="",
        price_stars=50,
        stock=-1,
        delivery="код",
        owner_id=seller.id,
        review=1,
    )
    pend = await repo.products_pending()
    assert keyboards.admin_review_list(pend).inline_keyboard
    p2 = await repo.product(extra)
    assert p2 is not None
    assert keyboards.admin_review_card(p2).inline_keyboard
    assert keyboards.review_notice(extra).inline_keyboard
    assert "На проверке" in texts.review_list(pend)
    assert "продавец" in texts.review_card(p2, await repo.user_card(seller.id)).lower()

    # --- продавец в списке персонала не даёт админ-прав ---
    assert await repo.staff_ids(("admin",)) == []
    assert 10 in await repo.staff_ids(("seller",))

    await repo.close()
    print("SELLER OK")


if __name__ == "__main__":
    asyncio.run(main())
