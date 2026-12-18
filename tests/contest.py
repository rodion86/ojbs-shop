"""Тест конкурса: приз 1000 🪙, случайный победитель, билеты, раунды, тексты."""

from __future__ import annotations

import asyncio
import os
import random
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "russia_cruck,don0s1k")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import contest, currency, keyboards, texts  # noqa: E402
from bot.database import Repo  # noqa: E402


def check_pure() -> None:
    assert contest.DEFAULT_PRIZE_TOKENS == 1000
    assert contest.MIN_PRIZE_TOKENS == 1
    assert contest.MAX_PRIZE_TOKENS == 1_000_000

    # разбор суммы приза
    assert contest.parse_prize_tokens("1000") == 1000
    assert contest.parse_prize_tokens(" 1 000 ") == 1000
    assert contest.parse_prize_tokens("1000 🪙") == 1000
    assert contest.parse_prize_tokens("1000 баксов") == 1000
    assert contest.parse_prize_tokens("1,000") == 1000
    assert contest.parse_prize_tokens("1") == 1
    assert contest.parse_prize_tokens("1000000") == 1_000_000
    assert contest.parse_prize_tokens("0") is None
    assert contest.parse_prize_tokens("-50") is None
    assert contest.parse_prize_tokens("1000001") is None
    assert contest.parse_prize_tokens("abc") is None
    assert contest.parse_prize_tokens("") is None

    # случайный выбор: пусто/один/много
    assert contest.pick_winner([]) is None
    assert contest.pick_winner([None]) is None
    only = {"user_id": 42}
    assert contest.pick_winner([only]) is only
    pool = [{"user_id": i} for i in range(1, 5)]
    counts: Counter[int] = Counter()
    rng = random.Random(12345)
    for _ in range(4000):
        picked = contest.pick_winner(pool, rng)
        assert picked in pool
        counts[int(picked["user_id"])] += 1
    assert set(counts) == {1, 2, 3, 4}
    assert all(800 < n < 1200 for n in counts.values()), counts
    assert contest.pick_winner(pool) in pool

    # отображение имён и HTML-безопасность
    assert contest.display_name("ivan", "Иван", 7) == "Иван (@ivan)"
    assert contest.display_name(None, "Иван", 7) == "Иван"
    assert contest.display_name("@ivan", None, 7) == "@ivan"
    assert contest.display_name(None, None, 7) == "id 7"
    mention = contest.contest_mention("ivan", "<Иван&>", 7)
    assert "&lt;Иван&amp;&gt;" in mention and "https://t.me/ivan" in mention
    mention_id = contest.contest_mention(None, "A&B", 7)
    assert "tg://user?id=7" in mention_id and "A&amp;B" in mention_id
    assert contest.escape('a<b>"c"') == "a&lt;b&gt;&quot;c&quot;"

    # полоска прогресса
    assert contest.progress_bar(0, 10, 10) == "▱" * 10
    assert contest.progress_bar(10, 10, 10) == "▰" * 10
    assert len(contest.progress_bar(5, 10, 10)) == 10
    assert contest.progress_bar(1, 0, 5) == "▱" * 5

    # кадры анимации: задержки положительные, кадров достаточно
    assert len(contest.JOIN_STEPS) >= 4
    assert len(contest.DRAW_STEPS) >= 6
    assert all(d > 0 for _, _, d in contest.JOIN_STEPS)
    assert all(d > 0 for _, _, d in contest.DRAW_STEPS)
    assert contest.DRAW_STEPS[-1][0] == "🎆"
    print("contest pure: ok")


async def check_db(tmp: Path) -> None:
    repo = Repo(tmp)
    await repo.connect()

    # стартовое состояние
    assert await repo.contest_round() == 1
    assert await repo.contest_prize() == 1000
    assert await repo.contest_entry_count() == 0
    assert await repo.contest_entries() == []
    assert await repo.recent_contest_winners() == []

    # один бесплатный билет на человека
    u1, u2, u3 = 900001, 900002, 900003
    await repo.touch_user(u1, "ivan", "Иван")
    await repo.touch_user(u2, None, "Без ника")
    await repo.touch_user(u3, "tretiy", None)
    assert await repo.contest_entered(u1) is False
    assert await repo.contest_enter(u1) is True
    assert await repo.contest_enter(u1) is False
    assert await repo.contest_entered(u1) is True
    assert await repo.contest_enter(u2) is True
    assert await repo.contest_enter(u3) is True
    assert await repo.contest_entry_count() == 3
    entries = await repo.contest_entries()
    assert [int(e["user_id"]) for e in entries] == [u1, u2, u3]
    assert entries[0]["username"] == "ivan" and entries[0]["first_name"] == "Иван"
    limited = await repo.contest_entries(limit=2)
    assert len(limited) == 2
    print("contest entries: ok")

    # приз меняется админом
    assert await repo.set_contest_prize(2500) == 2500
    assert await repo.contest_prize() == 2500
    assert await repo.set_contest_prize(1000) == 1000
    assert await repo.contest_prize() == 1000

    # розыгрыш: победитель получает 1000 🪙, журнал и история, раунд +1
    winner = entries[1]
    before = await repo.balance_of(u2)
    assert before == 0
    finished = await repo.contest_draw_finish(1, winner, 1000, drawn_by=777)
    assert finished is True
    assert await repo.balance_of(u2) == 1000
    assert await repo.balance_of(u1) == 0
    assert await repo.contest_round() == 2
    assert await repo.contest_entry_count() == 0
    assert await repo.contest_entered(u2) is False
    # старые билеты остались в истории раунда 1
    assert await repo.contest_entry_count(1) == 3
    # повторный розыгрыш того же раунда не проходит и не начисляет ещё раз
    assert await repo.contest_draw_finish(1, winner, 1000, drawn_by=777) is False
    assert await repo.balance_of(u2) == 1000

    winners = await repo.recent_contest_winners(5)
    assert len(winners) == 1
    w = winners[0]
    assert int(w["round"]) == 1 and int(w["user_id"]) == u2
    assert int(w["prize_tokens"]) == 1000 and int(w["drawn_by"]) == 777
    assert w["first_name"] == "Без ника"

    ledger = await repo.token_ledger(u2, 5)
    assert ledger[0]["kind"] == "contest" and int(ledger[0]["delta"]) == 1000
    assert "конкурс #1" in ledger[0]["note"]

    # второй раунд: те же люди могут получить новый билет
    assert await repo.contest_enter(u2) is True
    assert await repo.contest_enter(u1) is True
    assert await repo.contest_entry_count(2) == 2
    entries2 = await repo.contest_entries(2)
    assert int(entries2[0]["user_id"]) == u2
    # победитель второго раунда с другим призом
    assert await repo.contest_draw_finish(2, entries2[0], 500, drawn_by=777)
    assert await repo.balance_of(u2) == 1500
    assert await repo.contest_round() == 3
    winners = await repo.recent_contest_winners(5)
    assert len(winners) == 2 and int(winners[0]["round"]) == 2
    print("contest draw: ok")

    # клавиатуры
    cats = await repo.categories()
    counts = await repo.counts_by_category()
    main_btns = [
        (b.text, b.callback_data)
        for row in keyboards.main_menu(cats, counts).inline_keyboard
        for b in row
    ]
    assert any(cb == "contest" for _, cb in main_btns), main_btns
    assert any(
        "Конкурс" in text and "1 000 🪙" in text for text, _ in main_btns
    ), main_btns
    admin_btns = [
        (b.text, b.callback_data)
        for row in keyboards.admin_menu().inline_keyboard
        for b in row
    ]
    assert ("🎉 Конкурс", "adm:contest") in admin_btns, admin_btns
    assert ("🎁 Барабан", "adm:wheel") in admin_btns, admin_btns
    assert ("🪙 Токены", "adm:tokens") in admin_btns, admin_btns

    not_entered = [
        (b.text, b.callback_data)
        for row in keyboards.contest_kb(False).inline_keyboard
        for b in row
    ]
    assert any(cb == "contest:join" for _, cb in not_entered), not_entered
    entered = [
        (b.text, b.callback_data)
        for row in keyboards.contest_kb(True).inline_keyboard
        for b in row
    ]
    assert not any(cb == "contest:join" for _, cb in entered), entered
    assert keyboards.contest_winner_kb().inline_keyboard

    admin_no = [
        b.callback_data for row in keyboards.admin_contest_kb(False).inline_keyboard for b in row
    ]
    assert "adm:cdraw" not in admin_no and "adm:contest" in admin_no, admin_no
    admin_yes = [
        b.callback_data for row in keyboards.admin_contest_kb(True).inline_keyboard for b in row
    ]
    assert "adm:cdraw" in admin_yes and "adm:cprize" in admin_yes, admin_yes
    confirm_cbs = [
        b.callback_data
        for row in keyboards.admin_contest_confirm(3).inline_keyboard
        for b in row
    ]
    assert "adm:cdraw_yes:3" in confirm_cbs and "adm:contest" in confirm_cbs
    assert keyboards.admin_contest_result_kb().inline_keyboard
    print("contest keyboards: ok")

    # тексты
    home = texts.contest_home(1000, 3, False, 2, winners)
    assert "1 000 🪙" in home and "Раунд" in home and "#2" in home, home
    assert "Участников: <b>3</b>" in home and "пока не взят" in home
    assert "Прошлые победители" in home and "Без ника" in home
    home_in = texts.contest_home(1000, 3, True, 2)
    assert "в игре ✅" in home_in and "Ты уже в розыгрыше" in home_in
    for i in range(len(contest.JOIN_STEPS)):
        frame = texts.contest_joining(i)
        assert frame and "🎟" in frame
    joined = texts.contest_joined("Иван", 1000, 1, 2)
    assert "ТЫ В РОЗЫГРЫШЕ" in joined and "1 000 🪙" in joined
    assert "Билет" in joined and "Иван" in joined
    assert "&lt;x&gt;" in texts.contest_joined("<x>", 1000, 1, 1)

    admin_text = texts.contest_admin(1000, 2, 2, entries2, winners)
    assert "Конкурс · панель" in admin_text and "1 000 🪙" in admin_text
    assert "Билеты раунда #2" in admin_text and "Без ника" in admin_text
    admin_empty = texts.contest_admin(1000, 1, 0, [], [])
    assert "Участников пока нет" in admin_empty
    confirm = texts.contest_draw_confirm(1000, 3)
    assert "Разыграть победителя" in confirm and "1 000 🪙" in confirm and "3" in confirm
    for i in range(len(contest.DRAW_STEPS)):
        assert "Розыгрыш конкурса" in texts.contest_drawing(i)
    mention = contest.contest_mention("ivan", "Иван", u1)
    result = texts.contest_winner(1, 1000, mention, 3, 1000)
    assert "ПОБЕДИТЕЛЬ РАУНДА #1" in result and "https://t.me/ivan" in result
    assert "1 000 🪙" in result and "3" in result
    notice = texts.contest_win_notice(1000, 1, 1000)
    assert "ТЫ ВЫИГРАЛ КОНКУРС" in notice and "1 000 🪙" in notice
    ask = texts.contest_prize_ask(1000)
    assert "1 000 🪙" in ask and "1000000" in ask
    assert "1000000" in texts.CONTEST_PRIZE_BAD
    print("contest texts: ok")

    await repo.close()

    # миграция на живой базе: товары целы, конкурс создан без сброса данных
    live = Path(__file__).resolve().parent.parent / "data" / "shop.db"
    if live.exists():
        copy = tmp.parent / "live_copy.db"
        shutil.copy(live, copy)
        r2 = Repo(copy)
        await r2.connect()
        items = await r2.products(active_only=False)
        assert len(items) >= 7, len(items)
        assert await r2.contest_round() >= 1
        assert await r2.contest_prize() >= 1
        assert await r2.contest_entry_count() >= 0
        await r2.close()
        print("live db migration: ok")


async def main() -> None:
    check_pure()
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    await check_db(tmp)
    print("CONTEST OK")


asyncio.run(main())
