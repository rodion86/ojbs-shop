"""Конкурс на 1000 🪙: бесплатный билет, случайный победитель, админ-панель.

Пользователь жмёт «Участвовать» — получает один билет в текущий раунд.
Админ разыгрывает победителя: SystemRandom выбирает билет из всех участников,
приз сразу зачисляется на баланс, победитель получает уведомление, а конкурс
открывает следующий раунд. Двойной тап и гонки закрыты блокировкой и
условным переходом раунда в БД.
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import contest as contest_logic
from bot import texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import (
    admin_contest_confirm,
    admin_contest_kb,
    admin_contest_result_kb,
    cancel_kb,
    contest_kb,
    contest_winner_kb,
)

router = Router(name="contest")
log = logging.getLogger(__name__)

# Один розыгрыш и одна запись в раунд за раз — без двойных билетов и призов.
_contest_lock = asyncio.Lock()


class ContestAdmin(StatesGroup):
    prize = State()


def _is_admin(event: Message | CallbackQuery, cfg: Config) -> bool:
    user = event.from_user
    return user is not None and cfg.is_admin(user)


def _tail_int(data: str | None) -> int | None:
    if not data:
        return None
    try:
        return int(data.rsplit(":", 1)[-1])
    except (IndexError, ValueError):
        return None


def _display_user(user: object) -> str:
    first = getattr(user, "first_name", None) or ""
    uname = getattr(user, "username", None) or ""
    uid = int(getattr(user, "id", 0) or 0)
    return contest_logic.display_name(uname, first, uid)


async def _show(call: CallbackQuery, text: str, kb: object) -> None:
    msg = call.message
    if msg is None:
        return
    if getattr(msg, "photo", None):
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        await msg.answer(text, reply_markup=kb)
        return
    try:
        await msg.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await msg.answer(text, reply_markup=kb)


async def _edit_or_send(msg: Message, text: str, kb: object | None = None) -> None:
    try:
        await msg.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await msg.answer(text, reply_markup=kb)


async def _play_animation(
    msg: Message, frames: list[tuple[str, float]]
) -> Message:
    """Покадровая анимация редактированием сообщения. Возвращает живое сообщение."""
    if not frames:
        return msg
    current = msg
    try:
        await current.edit_text(frames[0][0])
    except TelegramBadRequest:
        current = await current.answer(frames[0][0])
    for frame, delay in frames[1:]:
        await asyncio.sleep(delay)
        try:
            await current.edit_text(frame)
        except TelegramRetryAfter as exc:
            await asyncio.sleep(float(exc.retry_after) + 0.5)
            try:
                await current.edit_text(frame)
            except TelegramBadRequest:
                pass
        except TelegramBadRequest:
            pass
    await asyncio.sleep(frames[-1][1])
    return current


async def _user_view(repo: Repo, user_id: int) -> tuple[str, object]:
    round_no = await repo.contest_round()
    prize = await repo.contest_prize()
    count = await repo.contest_entry_count(round_no)
    entered = await repo.contest_entered(user_id, round_no)
    winners = await repo.recent_contest_winners(3)
    return (
        texts.contest_home(prize, count, entered, round_no, winners),
        contest_kb(entered),
    )


async def _admin_view(
    event: Message | CallbackQuery, repo: Repo, *, edit: bool
) -> None:
    round_no = await repo.contest_round()
    prize = await repo.contest_prize()
    count = await repo.contest_entry_count(round_no)
    entries = await repo.contest_entries(round_no, limit=15)
    winners = await repo.recent_contest_winners(5)
    text = texts.contest_admin(prize, round_no, count, entries, winners)
    kb = admin_contest_kb(count > 0)
    if isinstance(event, CallbackQuery) and event.message is not None:
        if edit:
            await _edit_or_send(event.message, text, kb)
        else:
            await event.message.answer(text, reply_markup=kb)
    elif isinstance(event, Message):
        await event.answer(text, reply_markup=kb)


# ---------------- сторона покупателя ----------------
@router.message(Command("contest"))
async def cmd_contest(message: Message, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None:
        return
    await state.clear()
    text, kb = await _user_view(repo, message.from_user.id)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "contest")
async def cb_contest(
    call: CallbackQuery, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    await state.clear()
    text, kb = await _user_view(repo, call.from_user.id)
    await _show(call, text, kb)
    await call.answer()


@router.callback_query(F.data == "contest:join")
async def cb_contest_join(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    user = call.from_user

    async with _contest_lock:
        round_no = await repo.contest_round()
        prize = await repo.contest_prize()
        entered = await repo.contest_entered(user.id, round_no)
        if not entered:
            entered = not await repo.contest_enter(user.id, round_no)
        count = await repo.contest_entry_count(round_no)

    if entered:
        await call.answer("Ты уже в розыгрыше 🎟", show_alert=True)
        text, kb = await _user_view(repo, user.id)
        await _show(call, text, kb)
        return

    await call.answer("🎟 Билет получен!")
    frames = [
        (texts.contest_joining(i), contest_logic.JOIN_STEPS[i][2])
        for i in range(len(contest_logic.JOIN_STEPS))
    ]
    animated = await _play_animation(call.message, frames)
    final_text = texts.contest_joined(_display_user(user), prize, count, round_no)
    await _edit_or_send(animated, final_text, contest_kb(True))
    log.info(
        "contest entry: round=%s user=%s count=%s", round_no, user.id, count
    )


# ---------------- админка конкурса ----------------
@router.callback_query(F.data == "adm:contest")
async def cb_admin_contest(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    await _admin_view(call, repo, edit=True)
    await call.answer()


@router.callback_query(F.data == "adm:cprize")
async def cb_admin_cprize(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    current = await repo.contest_prize()
    await state.set_state(ContestAdmin.prize)
    await call.message.edit_text(
        texts.contest_prize_ask(current),
        reply_markup=cancel_kb("adm:contest"),
    )
    await call.answer()


@router.message(StateFilter(ContestAdmin.prize))
async def on_contest_prize(
    message: Message, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = contest_logic.parse_prize_tokens(message.text or "")
    if value is None:
        await message.answer(
            texts.CONTEST_PRIZE_BAD, reply_markup=cancel_kb("adm:contest")
        )
        return
    await repo.set_contest_prize(value)
    await state.clear()
    log.info("contest prize set: %s by %s", value, message.from_user.id)
    await _admin_view(message, repo, edit=False)


@router.callback_query(F.data == "adm:cdraw")
async def cb_admin_cdraw(
    call: CallbackQuery, cfg: Config, repo: Repo
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    round_no = await repo.contest_round()
    prize = await repo.contest_prize()
    count = await repo.contest_entry_count(round_no)
    if count <= 0:
        await call.answer("Участников пока нет — розыгрыш не нужен", show_alert=True)
        await _admin_view(call, repo, edit=True)
        return
    await call.message.edit_text(
        texts.contest_draw_confirm(prize, count),
        reply_markup=admin_contest_confirm(round_no),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:cdraw_yes:"))
async def cb_admin_cdraw_yes(
    call: CallbackQuery, cfg: Config, repo: Repo, bot: Bot
) -> None:
    if not _is_admin(call, cfg) or call.message is None or call.from_user is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    confirm_round = _tail_int(call.data)
    if confirm_round is None:
        await call.answer()
        return

    async with _contest_lock:
        round_no = await repo.contest_round()
        if round_no != confirm_round:
            await call.answer("Раунд уже изменился — обновляю", show_alert=True)
            await _admin_view(call, repo, edit=True)
            return
        prize = await repo.contest_prize()
        entries = await repo.contest_entries(round_no)
        if not entries:
            await call.answer("Участников нет", show_alert=True)
            await _admin_view(call, repo, edit=True)
            return
        winner = contest_logic.pick_winner(entries)
        if winner is None:
            await call.answer("Не получилось выбрать победителя", show_alert=True)
            return
        finished = await repo.contest_draw_finish(
            round_no, winner, prize, call.from_user.id
        )
        if not finished:
            await call.answer("Розыгрыш уже прошёл — обновляю", show_alert=True)
            await _admin_view(call, repo, edit=True)
            return
        count = len(entries)
        winner_id = int(winner["user_id"])

    await call.answer("🎲 Победитель выбран!")
    frames = [
        (texts.contest_drawing(i), contest_logic.DRAW_STEPS[i][2])
        for i in range(len(contest_logic.DRAW_STEPS))
    ]
    animated = await _play_animation(call.message, frames)

    balance = await repo.balance_of(winner_id)
    winner_username = winner.get("username")
    winner_first = winner.get("first_name")
    mention = contest_logic.contest_mention(
        winner_username,  # type: ignore[arg-type]
        winner_first,  # type: ignore[arg-type]
        winner_id,
    )
    result = texts.contest_winner(round_no, prize, mention, count, balance)
    await _edit_or_send(animated, result, admin_contest_result_kb())

    try:
        await bot.send_message(
            winner_id,
            texts.contest_win_notice(prize, round_no, balance),
            reply_markup=contest_winner_kb(),
        )
    except Exception as exc:  # noqa: BLE001 — победитель мог закрыть бота
        log.info("уведомление победителю %s не ушло: %s", winner_id, exc)

    log.info(
        "contest draw: round=%s prize=%s winner=%s entries=%s admin=%s balance=%s",
        round_no,
        prize,
        winner_id,
        count,
        call.from_user.id,
        balance,
    )
