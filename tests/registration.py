"""Регистрация по номеру и счётчик непрочитанного. Без сети."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "russia_cruck")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import keyboards, registration, roles, texts  # noqa: E402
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
    assert cfg.is_admin(FakeUser(1, "Russia_Cruck")) is True

    # --- нормализация номера ---
    assert registration.normalize_phone("8 (999) 123-45-67") == "+79991234567"
    assert registration.normalize_phone("+7 999 123 45 67") == "+79991234567"
    assert registration.normalize_phone("9991234567") == "+9991234567"
    assert registration.normalize_phone("mooo") == ""

    # --- клавиатура с контактом ---
    kb = keyboards.phone_kb()
    assert kb.keyboard[0][0].request_contact is True
    assert kb.keyboard[0][0].text == texts.PHONE_BUTTON_TEXT

    # --- сохранение и чтение ---
    assert await repo.phone_of(42) is None
    await repo.set_phone(42, "+79990001122", "buyer", "Вася")
    assert await repo.phone_of(42) == "+79990001122"
    assert await repo.registered_count() == 1

    rows = await repo.registered(limit=10)
    assert len(rows) == 1
    assert rows[0]["id"] == 42
    assert rows[0]["phone"] == "+79990001122"
    assert rows[0]["username"] == "buyer"
    assert rows[0]["orders"] == 0

    # повторный контакт не плодит дублей и сохраняет дату регистрации
    first_at = str(rows[0]["registered_at"])
    await repo.set_phone(42, "+79995554433", None, None)
    assert await repo.phone_of(42) == "+79995554433"
    assert await repo.registered_count() == 1
    rows = await repo.registered(limit=10)
    assert str(rows[0]["registered_at"]) == first_at
    assert rows[0]["username"] == "buyer"

    # --- карточка админа показывает номер ---
    card = texts.admin_registered(rows, 1)
    assert "+79995554433" in card and "Вася" in card

    # --- счётчик непрочитанного в обращениях ---
    tid = await repo.create_ticket(7)
    await repo.add_ticket_message(tid, 7, "buyer", "первое")
    await repo.add_ticket_message(tid, 7, "buyer", "второе")
    ticket = await repo.ticket(tid)
    assert ticket is not None and int(ticket["unread"]) == 2

    await repo.add_ticket_message(tid, 1, "admin", "ответ")
    ticket = await repo.ticket(tid)
    assert int(ticket["unread"]) == 2, "ответ персонала не должен накручивать счётчик"

    stats = await repo.ticket_stats()
    assert stats["unread"] == 2, stats
    assert "Новых сообщений: <b>2</b>" in texts.ticket_card(
        ticket, await repo.ticket_messages(tid, limit=10), viewer_role=roles.ADMIN
    )
    assert "Новых сообщений: <b>2</b>" in texts.staff_panel(stats)

    await repo.clear_unread(tid)
    ticket = await repo.ticket(tid)
    assert int(ticket["unread"]) == 0
    assert (await repo.ticket_stats())["unread"] == 0

    # --- статистика панели знает про регистрации ---
    stats_all = await repo.stats()
    assert stats_all["registered"] == 1, stats_all

    await repo.close()
    print("REGISTRATION OK")


if __name__ == "__main__":
    asyncio.run(main())
