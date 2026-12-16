"""Ежедневный бонус-барабан: один прокрут в 24 часа + админка призов.

Приз — товар из магазина: выигрыш списывает единицу и отправляет текст
выдачи, как при оплате. Чем меньше процент приза, тем длиннее и богаче
анимация вращения.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import texts, wheel
from bot.config import Config
from bot.database import Product, Repo
from bot.keyboards import (
    admin_wheel_card as admin_wheel_card_kb,
    admin_wheel_kb,
    admin_wheel_pick,
    back_menu,
    cancel_kb,
    wheel_delete_confirm,
    wheel_kb,
    wheel_result_kb,
)

router = Router(name="wheel")
log = logging.getLogger(__name__)

# Два быстрых тапа не должны дать два прокрута.
_spin_lock = asyncio.Lock()


class WheelAdmin(StatesGroup):
    chance = State()


def _is_admin(event: Message | CallbackQuery, cfg: Config) -> bool:
    user = event.from_user
    return user is not None and cfg.is_admin(user)


def _tail_int(data: str | None) -> int | None:
    if not data:
        return None
    try:
        return int(data.split(":", 2)[2])
    except (IndexError, ValueError):
        return None


async def _eligible(repo: Repo) -> tuple[list[dict[str, object]], float]:
    """Активные призы с живым товаром в наличии + сумма их шансов."""
    out: list[dict[str, object]] = []
    for p in await repo.wheel_prizes():
        if not int(p["active"]):
            continue
        if int(p["stock"]) == 0:
            continue
        out.append(p)
    total = sum(float(p["chance"]) for p in out)
    return out, total


def _with_shares(
    prizes: list[dict[str, object]], total: float
) -> list[dict[str, object]]:
    return [
        dict(p, share=wheel.effective_chance(float(p["chance"]), total))
        for p in prizes
    ]


async def _left(repo: Repo, user_id: int) -> int:
    return wheel.cooldown_left(await repo.last_wheel_spin(user_id))


async def _wheel_screen(repo: Repo, user_id: int) -> tuple[str, object]:
    prizes, total = await _eligible(repo)
    left = await _left(repo, user_id)
    text = texts.wheel_home(_with_shares(prizes, total), left)
    can_spin = bool(prizes) and total > 0 and left <= 0
    kb = wheel_kb(can_spin, wheel.format_left(left) if left else "")
    return text, kb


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


# ---------------- сторона покупателя ----------------
@router.message(Command("bonus"))
async def cmd_bonus(message: Message, repo: Repo) -> None:
    if message.from_user is None:
        return
    text, kb = await _wheel_screen(repo, message.from_user.id)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "wheel")
async def cb_wheel(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    text, kb = await _wheel_screen(repo, call.from_user.id)
    await _show(call, text, kb)
    await call.answer()


@router.callback_query(F.data == "wheel:spin")
async def cb_spin(call: CallbackQuery, repo: Repo, cfg: Config) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    user = call.from_user

    async with _spin_lock:
        left = await _left(repo, user.id)
        if left > 0:
            await call.answer(
                f"Следующий прокрут через {wheel.format_left(left, precise=True)}",
                show_alert=True,
            )
            return

        prizes, total = await _eligible(repo)
        if not prizes or total <= 0:
            await call.answer("Барабан пока пуст — заходи позже.", show_alert=True)
            return

        winner: dict[str, object] | None = None
        product: Product | None = None
        pool = list(prizes)
        while pool:
            candidate = wheel.choose_prize(pool)
            if candidate is None:
                break
            item = await repo.product(int(candidate["product_id"]))
            if item is None or not item.in_stock:
                pool = [p for p in pool if int(p["id"]) != int(candidate["id"])]
                continue
            if not item.unlimited and not await repo.take_one(item.id):
                pool = [p for p in pool if int(p["id"]) != int(candidate["id"])]
                continue
            winner, product = candidate, item
            break

        if winner is None or product is None:
            await call.answer("Призы закончились — заходи позже.", show_alert=True)
            return

        share = wheel.effective_chance(float(winner["chance"]), total)
        await repo.log_wheel_spin(
            user.id, int(winner["id"]), product.id, product.title, share
        )
        payload = (
            f"wheel:{user.id}:{int(winner['id'])}:{int(time.time())}:"
            f"{secrets.token_hex(3)}"
        )
        order_id = await repo.log_wheel_order(user.id, user.username, product, payload)

    await call.answer("Крутим! 🎰")
    tier, frames = wheel.animation(str(winner.get("emoji") or "🎁"), share)

    msg = call.message
    if getattr(msg, "photo", None):
        animated = await msg.answer(frames[0][0])
    else:
        animated = msg
        try:
            await animated.edit_text(frames[0][0])
        except TelegramBadRequest:
            pass

    for frame, delay in frames[1:]:
        await asyncio.sleep(delay)
        try:
            await animated.edit_text(frame)
        except TelegramRetryAfter as exc:
            await asyncio.sleep(float(exc.retry_after) + 0.5)
            try:
                await animated.edit_text(frame)
            except TelegramBadRequest:
                pass
        except TelegramBadRequest:
            pass

    await asyncio.sleep(0.4)
    result = texts.wheel_result(product, order_id, tier, share)
    try:
        await animated.edit_text(result, reply_markup=wheel_result_kb())
    except TelegramBadRequest:
        await msg.answer(result, reply_markup=wheel_result_kb())

    await msg.answer(
        texts.wheel_delivery(product, order_id, cfg),
        reply_markup=back_menu(),
    )
    log.info(
        "wheel: user=%s prize=%s product=%s share=%.2f order=%s tier=%s",
        user.id,
        winner["id"],
        product.id,
        share,
        order_id,
        tier,
    )


# ---------------- админка барабана ----------------
async def _admin_wheel_view(
    event: Message | CallbackQuery, repo: Repo, *, edit: bool
) -> None:
    prizes = await repo.wheel_prizes()
    text = texts.wheel_admin(prizes)
    kb = admin_wheel_kb(prizes)
    if edit and isinstance(event, CallbackQuery) and event.message is not None:
        try:
            await event.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await event.message.answer(text, reply_markup=kb)
    elif isinstance(event, Message):
        await event.answer(text, reply_markup=kb)
    elif isinstance(event, CallbackQuery) and event.message is not None:
        await event.message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "adm:wheel")
async def cb_admin_wheel(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    await _admin_wheel_view(call, repo, edit=True)
    await call.answer()


@router.callback_query(F.data == "adm:wadd")
async def cb_admin_wadd(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    items = [p for p in await repo.products(active_only=False) if not p.review]
    if not items:
        await call.answer("Сначала добавь товар в магазин", show_alert=True)
        return
    existing = {int(p["product_id"]) for p in await repo.wheel_prizes()}
    await call.message.edit_text(
        texts.WHEEL_PICK_PRODUCT,
        reply_markup=admin_wheel_pick(items, existing),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:wpick:"))
async def cb_admin_wpick(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _tail_int(call.data)
    product = await repo.product(pid) if pid else None
    if product is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    current = await repo.wheel_prize_for_product(product.id)
    await state.set_state(WheelAdmin.chance)
    await state.update_data(
        pid=product.id,
        prize_id=int(current["id"]) if current else 0,
    )
    await call.message.edit_text(
        texts.wheel_ask_chance(
            product.title, float(current["chance"]) if current else None
        ),
        reply_markup=cancel_kb("adm:wheel"),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:wp:"))
async def cb_admin_prize(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    prize_id = _tail_int(call.data)
    prize = await repo.wheel_prize(prize_id) if prize_id else None
    if prize is None:
        await call.answer("Приз не найден", show_alert=True)
        return
    prizes = await repo.wheel_prizes()
    total = sum(float(p["chance"]) for p in prizes if int(p["active"]))
    await call.message.edit_text(
        texts.wheel_admin_card(prize, total),
        reply_markup=admin_wheel_card_kb(prize),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:wch:"))
async def cb_admin_change_chance(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    prize_id = _tail_int(call.data)
    prize = await repo.wheel_prize(prize_id) if prize_id else None
    if prize is None:
        await call.answer("Приз не найден", show_alert=True)
        return
    await state.set_state(WheelAdmin.chance)
    await state.update_data(pid=int(prize["product_id"]), prize_id=prize_id)
    await call.message.edit_text(
        texts.wheel_ask_chance(str(prize["title"]), float(prize["chance"])),
        reply_markup=cancel_kb(f"adm:wp:{prize_id}"),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:wtog:"))
async def cb_admin_toggle(
    call: CallbackQuery, cfg: Config, repo: Repo
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    prize_id = _tail_int(call.data)
    if prize_id is None:
        await call.answer()
        return
    active = await repo.toggle_wheel_prize(prize_id)
    await call.answer("Включён" if active else "Выключен")
    prize = await repo.wheel_prize(prize_id)
    if prize is None:
        await _admin_wheel_view(call, repo, edit=True)
        return
    prizes = await repo.wheel_prizes()
    total = sum(float(p["chance"]) for p in prizes if int(p["active"]))
    await call.message.edit_text(
        texts.wheel_admin_card(prize, total),
        reply_markup=admin_wheel_card_kb(prize),
    )


@router.callback_query(F.data.startswith("adm:wdel:"))
async def cb_admin_delete_ask(
    call: CallbackQuery, cfg: Config, repo: Repo
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    prize_id = _tail_int(call.data)
    prize = await repo.wheel_prize(prize_id) if prize_id else None
    if prize is None:
        await call.answer("Приз не найден", show_alert=True)
        return
    await call.message.edit_text(
        f"🗑 Убрать приз <b>{prize['title']}</b> из барабана?\n\n"
        "Товар в магазине останется.",
        reply_markup=wheel_delete_confirm(prize_id),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:wdel_yes:"))
async def cb_admin_delete_yes(
    call: CallbackQuery, cfg: Config, repo: Repo
) -> None:
    if not _is_admin(call, cfg):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    prize_id = _tail_int(call.data)
    if prize_id is None:
        await call.answer()
        return
    await repo.delete_wheel_prize(prize_id)
    await call.answer("Приз убран")
    await _admin_wheel_view(call, repo, edit=True)


@router.message(StateFilter(WheelAdmin.chance))
async def on_chance(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = wheel.parse_chance(message.text or "")
    if value is None:
        await message.answer(
            texts.WHEEL_BAD_CHANCE, reply_markup=cancel_kb("adm:wheel")
        )
        return
    data = await state.get_data()
    prize_id = int(data.get("prize_id", 0) or 0)
    product_id = int(data.get("pid", 0) or 0)
    if prize_id:
        await repo.set_wheel_chance(prize_id, value)
    elif product_id:
        await repo.add_wheel_prize(product_id, value)
    await state.clear()
    await _admin_wheel_view(message, repo, edit=False)
