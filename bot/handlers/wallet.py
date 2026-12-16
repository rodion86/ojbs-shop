"""Внутренние токены: пополнение за звёзды, покупка товаров, выдача админом.

Курс 1 ⭐ = 2 🪙. Покупка за токены списывает баланс атомарно и отдаёт
товар тем же путём, что и оплата звёздами (текст выдачи + заказ в истории).
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, LabeledPrice, Message

from bot import currency, texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import (
    admin_buyer_card as admin_buyer_card_kb,
    admin_grant_cancel,
    admin_tokens_kb,
    back_menu,
    cancel_kb,
    wallet_custom_kb,
    wallet_kb,
)

router = Router(name="wallet")
log = logging.getLogger(__name__)

# Два быстрых тапа по «Купить за токены» не должны списать дважды.
_buy_lock = asyncio.Lock()


class WalletTopup(StatesGroup):
    stars = State()


class TokenGrant(StatesGroup):
    amount = State()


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


async def _send_topup_invoice(
    event: Message | CallbackQuery,
    repo: Repo,
    user_id: int,
    stars: int,
) -> bool:
    """Создаёт заказ на пополнение и выставляет счёт в звёздах."""
    if not currency.MIN_TOPUP_STARS <= stars <= currency.MAX_TOPUP_STARS:
        return False
    tokens = currency.tokens_for_stars(stars)
    payload = f"topup:{user_id}:{stars}:{int(time.time())}:{secrets.token_hex(3)}"
    await repo.create_token_order(user_id, tokens, stars, payload)
    label = texts.token_invoice_title(tokens)[:32]
    description = texts.token_invoice_description(stars, tokens)
    if isinstance(event, CallbackQuery):
        msg = event.message
        if msg is None:
            return False
        await msg.answer_invoice(
            title=label,
            description=description,
            payload=payload,
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=label, amount=stars)],
            protect_content=True,
        )
    else:
        await event.answer_invoice(
            title=label,
            description=description,
            payload=payload,
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=label, amount=stars)],
            protect_content=True,
        )
    return True


# ---------------- сторона покупателя ----------------
async def _wallet_view(repo: Repo, user_id: int) -> tuple[str, object]:
    balance = await repo.balance_of(user_id)
    topups = await repo.token_topups(user_id, 5)
    return texts.wallet_home(balance, topups), wallet_kb(balance)


@router.message(Command("tokens"))
async def cmd_tokens(message: Message, repo: Repo) -> None:
    if message.from_user is None:
        return
    text, kb = await _wallet_view(repo, message.from_user.id)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "wal")
async def cb_wallet(call: CallbackQuery, repo: Repo, state: FSMContext) -> None:
    if call.from_user is None or call.message is None:
        await call.answer()
        return
    await state.clear()
    text, kb = await _wallet_view(repo, call.from_user.id)
    await _show(call, text, kb)
    await call.answer()


@router.callback_query(F.data.startswith("wal:buy:"))
async def cb_wallet_buy(call: CallbackQuery, repo: Repo, state: FSMContext) -> None:
    if call.from_user is None:
        await call.answer()
        return
    await state.clear()
    stars = _tail_int(call.data)
    if stars is None or not currency.MIN_TOPUP_STARS <= stars <= currency.MAX_TOPUP_STARS:
        await call.answer("Сумма не подходит", show_alert=True)
        return
    ok = await _send_topup_invoice(call, repo, call.from_user.id, stars)
    await call.answer("Счёт выставлен" if ok else "Не получилось", show_alert=not ok)


@router.callback_query(F.data == "wal:custom")
async def cb_wallet_custom(call: CallbackQuery, repo: Repo, state: FSMContext) -> None:
    if call.from_user is None or call.message is None:
        await call.answer()
        return
    balance = await repo.balance_of(call.from_user.id)
    await state.set_state(WalletTopup.stars)
    await call.message.edit_text(
        texts.wallet_ask_stars(balance), reply_markup=wallet_custom_kb()
    )
    await call.answer()


@router.message(StateFilter(WalletTopup.stars))
async def on_topup_stars(message: Message, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None:
        return
    stars = currency.parse_positive_int(message.text or "")
    if stars is None or not currency.MIN_TOPUP_STARS <= stars <= currency.MAX_TOPUP_STARS:
        await message.answer(texts.WALLET_BAD_STARS, reply_markup=wallet_custom_kb())
        return
    await state.clear()
    ok = await _send_topup_invoice(message, repo, message.from_user.id, stars)
    if not ok:
        await message.answer(texts.WALLET_BAD_STARS)


@router.callback_query(F.data.startswith("tb:"))
async def cb_buy_tokens(call: CallbackQuery, repo: Repo, cfg: Config) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    pid = _tail_int(call.data)
    if pid is None:
        await call.answer()
        return
    user = call.from_user

    async with _buy_lock:
        p = await repo.product(pid)
        if p is None or not p.active or p.review:
            await call.answer("Товар недоступен", show_alert=True)
            return
        if not p.in_stock:
            await call.answer("Товар закончился", show_alert=True)
            return
        price = p.token_price
        if price <= 0:
            await call.answer("Цена не выставлена", show_alert=True)
            return
        balance = await repo.balance_of(user.id)
        if balance < price:
            missing = currency.shortfall(balance, price)
            await call.answer(
                f"Не хватает {currency.format_tokens(missing)}. "
                f"Баланс: {currency.format_tokens(balance)}",
                show_alert=True,
            )
            return
        if not await repo.spend_tokens(user.id, price, f"товар #{p.id} {p.title}"):
            await call.answer("Не хватает токенов", show_alert=True)
            return
        if not p.unlimited and not await repo.take_one(p.id):
            # Товар раскупили между проверкой и списанием — возвращаем токены.
            await repo.add_tokens(
                user.id, price, "refund", f"возврат за товар #{p.id}"
            )
            await call.answer("Товар только что раскупили — токены вернулись", show_alert=True)
            return
        balance = await repo.balance_of(user.id)
        payload = (
            f"tokens:{user.id}:{p.id}:{int(time.time())}:{secrets.token_hex(3)}"
        )
        order_id = await repo.log_token_purchase(
            user.id, user.username, p, price, payload
        )

    await call.answer("Оплачено токенами 🪙")
    await call.message.answer(
        texts.token_purchase_notice(order_id, p.title, price, balance)
    )
    await call.message.answer(
        texts.token_delivery(p, order_id, cfg), reply_markup=back_menu()
    )
    log.info(
        "token purchase: user=%s product=%s price=%s order=%s",
        user.id,
        p.id,
        price,
        order_id,
    )


# ---------------- админка токенов ----------------
@router.callback_query(F.data == "adm:tokens")
async def cb_admin_tokens(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    stats = await repo.token_stats()
    holders = await repo.token_holders(15)
    text = texts.admin_tokens(stats, holders)
    kb = admin_tokens_kb(texts.token_holders_kb_rows(holders))
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await call.message.answer(text, reply_markup=kb)
    await call.answer()


@router.callback_query(F.data.startswith("adm:tok:"))
async def cb_admin_tok(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    uid = _tail_int(call.data)
    if uid is None:
        await call.answer()
        return
    card = await repo.user_card(uid)
    if card is None:
        await call.answer("Пользователь не найден", show_alert=True)
        return
    balance = int(card.get("balance") or 0)
    who = str(card.get("first_name") or card.get("username") or uid)
    await state.set_state(TokenGrant.amount)
    await state.update_data(uid=uid)
    try:
        await call.message.edit_text(
            texts.ask_grant_amount(uid, who, balance),
            reply_markup=admin_grant_cancel(uid),
        )
    except TelegramBadRequest:
        await call.message.answer(
            texts.ask_grant_amount(uid, who, balance),
            reply_markup=admin_grant_cancel(uid),
        )
    await call.answer()


@router.message(StateFilter(TokenGrant.amount))
async def on_grant_amount(
    message: Message, cfg: Config, repo: Repo, state: FSMContext, bot: Bot
) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    data = await state.get_data()
    uid = int(data.get("uid", 0) or 0)
    if uid <= 0:
        await state.clear()
        await message.answer("Пользователь потерян. Открой карточку заново.", reply_markup=cancel_kb("adm"))
        return
    value = currency.parse_signed_int(message.text or "")
    if value is None or abs(value) > currency.MAX_GRANT_TOKENS:
        await message.answer(texts.GRANT_BAD, reply_markup=admin_grant_cancel(uid))
        return

    card = await repo.user_card(uid)
    if card is None:
        # Пользователь ещё не писал боту — создаём запись, чтобы баланс было куда класть.
        await repo.add_tokens(uid, 0, "admin", "init from admin")
        card = await repo.user_card(uid) or {"id": uid, "username": None, "first_name": None, "balance": 0}
    balance = int(card.get("balance") or 0)
    if value < 0 and balance < -value:
        await message.answer(
            texts.GRANT_NOT_ENOUGH,
            reply_markup=admin_grant_cancel(uid),
        )
        return

    admin_id = message.from_user.id
    new_balance = await repo.add_tokens(uid, value, "admin", f"admin:{admin_id}")
    who = str(card.get("first_name") or card.get("username") or uid)
    await state.clear()

    # Уведомляем владельца баланса — молча не двигаем чужие токены.
    try:
        await bot.send_message(uid, texts.tokens_granted(value, new_balance))
    except Exception as exc:  # noqa: BLE001 — пользователь мог заблокировать бота
        log.info("уведомление о токенах %s не ушло: %s", uid, exc)

    await message.answer(
        texts.grant_done(who, value, new_balance),
        reply_markup=admin_buyer_card_kb(uid, card.get("username")),
    )
    log.info(
        "admin %s tokens %+d -> user %s, balance %s",
        admin_id,
        value,
        uid,
        new_balance,
    )
