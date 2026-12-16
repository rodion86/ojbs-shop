"""Роли, обращения и панель поддержки без сети."""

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


async def main() -> None:
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    repo = Repo(tmp)
    await repo.connect()
    cfg = make_cfg(tmp)

    owner = FakeUser(1, "Russia_Cruck")
    seller = FakeUser(2, "don0s1k")
    helper = FakeUser(3, "helper")
    buyer = FakeUser(4, "buyer")

    # --- роли ---
    assert await roles.role_of(cfg, repo, owner) == roles.ADMIN
    assert await roles.role_of(cfg, repo, helper) is None

    await repo.set_role(user_id=3, username="helper", role="support", added_by=1)
    assert await roles.role_of(cfg, repo, helper) == roles.SUPPORT
    assert await roles.can_support(cfg, repo, helper) is True
    assert await roles.can_admin(cfg, repo, helper) is False
    print("support role: ok")

    # повышение снимает прошлую запись, UNIQUE не срабатывает
    await repo.set_role(user_id=3, username="helper", role="admin", added_by=1)
    assert await roles.role_of(cfg, repo, helper) == roles.ADMIN
    await repo.set_role(user_id=3, username="helper", role="support", added_by=1)
    assert len([r for r in await repo.staff_list() if r["username"] == "helper"]) == 1
    print("role upgrade/downgrade: ok")

    # роль по нику, без id (человек ещё не писал боту)
    await repo.set_role(user_id=None, username="@Ghost", role="support", added_by=1)
    ghost = FakeUser(99, "ghost")
    assert await roles.role_of(cfg, repo, ghost) == roles.SUPPORT
    print("role by username: ok")

    # снятие по ключу
    assert await repo.remove_role("n:ghost") is True
    assert await roles.role_of(cfg, repo, ghost) is None
    assert await repo.remove_role("u:3") is True
    assert await roles.role_of(cfg, repo, helper) is None
    await repo.set_role(user_id=3, username="helper", role="support", added_by=1)
    print("remove role: ok")

    # владелец биндится в staff
    await roles.bind_owner(cfg, repo, owner)
    await roles.bind_owner(cfg, repo, owner)
    rows = [r for r in await repo.staff_list() if r["role"] == "admin"]
    assert len(rows) == 1, rows
    print("bind owner: ok (без дублей)")

    # --- обращения ---
    await repo.touch_user(4, "buyer", "Вася")
    assert await repo.active_ticket(4) is None

    tid = await repo.create_ticket(4)
    await repo.add_ticket_message(tid, 4, "buyer", "не пришёл товар")
    ticket = await repo.ticket(tid)
    assert ticket and ticket["status"] == "open"
    assert ticket["buyer_username"] == "buyer"
    print("ticket created:", tid)

    assert await repo.active_ticket(4) is not None

    # поддержка берёт в работу
    assert await repo.take_ticket(tid, 3) is True
    assert await repo.take_ticket(tid, 2) is False  # уже занято
    assert (await repo.ticket(tid))["status"] == "taken"

    await repo.add_ticket_message(tid, 3, "support", "сейчас посмотрю")
    msgs = await repo.ticket_messages(tid)
    assert [m["author_role"] for m in msgs] == ["buyer", "support"], msgs
    print("take + messages: ok")

    # эскалация
    assert await repo.escalate_ticket(tid) is True
    assert await repo.escalate_ticket(tid) is False
    assert (await repo.ticket(tid))["status"] == "escalated"
    print("escalate: ok")

    # закрытие
    assert await repo.close_ticket(tid) is True
    assert await repo.close_ticket(tid) is False
    assert await repo.active_ticket(4) is None
    print("close: ok")

    stats = await repo.ticket_stats()
    assert stats["open"] == 0 and stats["closed"] == 1 and stats["unread"] == 0, stats

    # второй тикет и списки
    tid2 = await repo.create_ticket(4)
    await repo.add_ticket_message(tid2, 4, "buyer", "вопрос по цене")
    opened = await repo.tickets(("open",), 10)
    assert len(opened) == 1 and opened[0]["messages"] == 1
    print("tickets list: ok")

    # --- тексты и клавиатуры ---
    ticket = await repo.ticket(tid2) or {}
    msgs = await repo.ticket_messages(tid2)
    for viewer in ("admin", "support"):
        body = texts.ticket_card(ticket, msgs, viewer_role=viewer)
        assert "Обращение" in body and "buyer" in body
    assert "заказов поддержке недоступны" in texts.ticket_card(
        ticket, msgs, viewer_role="support"
    )
    print("ticket card texts: ok")

    kb_support = keyboards.ticket_card(ticket, is_admin=False)
    labels = [b.text for row in kb_support.inline_keyboard for b in row]
    assert any("Взять" in t for t in labels), labels
    assert any("Передать админу" in t for t in labels), labels
    assert not any("Карточка покупателя" in t for t in labels), labels

    kb_admin = keyboards.ticket_card(ticket, is_admin=True)
    labels_admin = [b.text for row in kb_admin.inline_keyboard for b in row]
    assert any("Карточка покупателя" in t for t in labels_admin), labels_admin
    assert not any("Передать админу" in t for t in labels_admin), labels_admin
    print("ticket keyboards: ok")

    # покупатель не видит имён — только роль
    assert texts.buyer_sees("support", "готово").startswith("🛟 Поддержка")
    assert texts.buyer_sees("admin", "готово").startswith("🛡 Администрация")
    assert "helper" not in texts.buyer_sees("support", "готово")
    print("anonymity: ok")

    # меню: поддержка видит свою панель, админ свою
    cats = await repo.categories()
    counts = await repo.counts_by_category()
    kb = keyboards.main_menu(cats, counts, is_admin=False, is_support=True)
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert "🛟 Панель поддержки" in labels
    assert not any("Панель управления" in t for t in labels)
    kb = keyboards.main_menu(cats, counts, is_admin=True)
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert "🛠 Панель управления" in labels
    kb = keyboards.main_menu(cats, counts)
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert not any("Панель" in t for t in labels)
    print("menus: ok")

    assert keyboards.staff_panel(stats).inline_keyboard
    assert keyboards.roles_kb([{"user_id": 3, "username": "helper", "role": "support"}]).inline_keyboard

    await repo.close()
    print("SUPPORT OK")


asyncio.run(main())
