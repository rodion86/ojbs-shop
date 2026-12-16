"""Пользовательские хендлеры: меню, каталог, карточка, покупка."""

from __future__ import annotations

import logging
import time
from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, LabeledPrice, Message

from bot import roles, texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import (
    back_menu,
    main_menu,
    product_card,
    product_list,
)

router = Router(name="user")
log = logging.getLogger(__name__)


async def _render(
    call: CallbackQuery,
    text: str,
    kb: object,
    photo_id: str | None = None,
) -> None:
    """Показывает экран. Фото и текст нельзя редактировать друг в друга —
    поэтому при наличии картинки сообщение пересоздаётся."""
    msg = call.message
    if msg is None:
        return
    if getattr(msg, "photo", None) or photo_id:
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        if photo_id:
            await msg.answer_photo(photo=photo_id, caption=text, reply_markup=kb)
        else:
            await msg.answer(text, reply_markup=kb)
        return
    try:
        await msg.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await msg.answer(text, reply_markup=kb)


async def render_menu(cfg: Config, repo: Repo, user: Any) -> tuple[str, object]:
    cats = await repo.categories()
    counts = await repo.counts_by_category()
    role = await roles.role_of(cfg, repo, user)
    kb = main_menu(
        cats,
        counts,
        is_admin=role == roles.ADMIN,
        is_support=role == roles.SUPPORT,
        is_seller=role == roles.SELLER,
    )
    uid = int(getattr(user, "id", 0) or 0)
    balance = await repo.balance_of(uid) if uid else 0
    return texts.main_menu(cfg, balance), kb


@router.message(CommandStart(deep_link=True))
async def cmd_start_deep(message: Message, command: CommandObject, cfg: Config, repo: Repo) -> None:
    """Диплинки с сайта: ?start=cat_pubg или ?start=prod_12."""
    if message.from_user is None:
        return
    await repo.touch_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    payload = (command.args or "").strip()

    if payload.startswith("cat_"):
        cat = await repo.category(payload[4:])
        if cat is not None:
            items = await repo.products(cat.slug, active_only=True)
            if items:
                await message.answer(
                    texts.catalog(cat.title, cat.emoji, len(items)),
                    reply_markup=product_list(cat.slug, items, 0),
                )
                return

    if payload.startswith("prod_"):
        pid = payload[5:]
        if pid.isdigit():
            p = await repo.product(int(pid))
            if p is not None and p.active:
                await message.answer(texts.product_card(p), reply_markup=product_card(p))
                return

    text, kb = await render_menu(cfg, repo, message.from_user)
    await message.answer(text, reply_markup=kb)


@router.message(CommandStart())
async def cmd_start(message: Message, cfg: Config, repo: Repo) -> None:
    if message.from_user is None:
        return
    log.info(
        "start: id=%s username=@%s name=%r",
        message.from_user.id,
        message.from_user.username or "-",
        message.from_user.first_name or "-",
    )
    await repo.touch_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    text, kb = await render_menu(cfg, repo, message.from_user)
    await message.answer(text, reply_markup=kb)


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    if message.from_user is None:
        return
    u = message.from_user
    uname = f"@{u.username}" if u.username else "не задан"
    await message.answer(
        "🪪 <b>Твои данные</b>\n"
        f"{texts.LINE}\n"
        f"ID: <code>{u.id}</code>\n"
        f"Username: {uname}\n\n"
        "Этот ID нужен администрации, если понадобится доступ."
    )


@router.message(Command("menu"))
@router.message(Command("shop"))
async def cmd_menu(message: Message, cfg: Config, repo: Repo) -> None:
    if message.from_user is None:
        return
    text, kb = await render_menu(cfg, repo, message.from_user)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "menu")
async def cb_menu(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    text, kb = await render_menu(cfg, repo, call.from_user)
    await _render(call, text, kb)
    await call.answer()


@router.callback_query(F.data == "cats")
async def cb_cats(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    text, kb = await render_menu(cfg, repo, call.from_user)
    await _render(call, text, kb)
    await call.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery) -> None:
    await call.answer()


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.data is None:
        await call.answer()
        return
    slug = call.data.split(":", 1)[1]
    cat = await repo.category(slug)
    if cat is None:
        await call.answer("Раздел не найден", show_alert=True)
        return
    items = await repo.products(slug, active_only=True)
    if not items:
        await _render(
            call,
            f"{cat.emoji} <b>{cat.title}</b>\n\nПозиций пока нет — заходи позже.",
            back_menu(),
        )
        await call.answer()
        return
    text = texts.catalog(cat.title, cat.emoji, len(items))
    await _render(call, text, product_list(slug, items, 0))
    await call.answer()


@router.callback_query(F.data.startswith("pl:"))
async def cb_product_page(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.data is None:
        await call.answer()
        return
    try:
        _, slug, page_raw = call.data.split(":", 2)
        page = int(page_raw)
    except ValueError:
        await call.answer()
        return
    cat = await repo.category(slug)
    items = await repo.products(slug, active_only=True)
    if cat is None or not items:
        await call.answer("Пусто", show_alert=True)
        return
    text = texts.catalog(cat.title, cat.emoji, len(items))
    await _render(call, text, product_list(slug, items, page))
    await call.answer()


@router.callback_query(F.data.startswith("p:"))
async def cb_product(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.data is None:
        await call.answer()
        return
    try:
        pid = int(call.data.split(":", 1)[1])
    except ValueError:
        await call.answer()
        return
    p = await repo.product(pid)
    if p is None or not p.active:
        await call.answer("Товар снят с продажи", show_alert=True)
        return
    await _render(call, texts.product_card(p), product_card(p), p.photo_id or None)
    await call.answer()


@router.callback_query(F.data == "prof")
async def cb_profile(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    orders = await repo.orders_of(call.from_user.id, limit=200)
    paid = [o for o in orders if o["status"] == "paid"]
    stars = sum(int(o["amount"]) for o in paid)
    name = call.from_user.first_name or call.from_user.username or "друг"
    balance = await repo.balance_of(call.from_user.id)
    await _render(
        call,
        texts.profile(name, call.from_user.id, len(paid), stars, balance),
        back_menu(),
    )
    await call.answer()


@router.callback_query(F.data == "hist")
async def cb_history(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    rows = await repo.orders_of(call.from_user.id, limit=15)
    await _render(call, texts.history(rows), back_menu())
    await call.answer()


# ---------------- покупка ----------------
@router.callback_query(F.data.startswith("b:"))
async def cb_buy(call: CallbackQuery, repo: Repo, cfg: Config) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    try:
        pid = int(call.data.split(":", 1)[1])
    except ValueError:
        await call.answer()
        return

    p = await repo.product(pid)
    if p is None or not p.active:
        await call.answer("Товар недоступен", show_alert=True)
        return
    if not p.in_stock:
        await call.answer(texts.out_of_stock(p).replace("<b>", "").replace("</b>", ""), show_alert=True)
        return
    if p.price_stars <= 0:
        await call.answer("Цена не выставлена", show_alert=True)
        return

    payload = f"order:{call.from_user.id}:{pid}:{int(time.time())}"
    await repo.create_order(
        user_id=call.from_user.id,
        username=call.from_user.username,
        product=p,
        payload=payload,
    )

    await call.message.answer_invoice(
        title=p.title[:32],
        description=texts.invoice_description(p),
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=p.title[:32], amount=p.price_stars)],
        protect_content=True,
    )
    await call.answer("Счёт выставлен")
