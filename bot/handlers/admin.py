"""Админ-панель: добавление, редактирование, скрытие, удаление товаров."""

from __future__ import annotations

import json
import logging
import re
import secrets
from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot import currency, roles, texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import (
    admin_buyer_card,
    admin_buyers,
    admin_categories,
    admin_category_kb,
    admin_delete_confirm,
    admin_menu,
    admin_online,
    admin_order_card as admin_order_card_view,
    admin_orders,
    admin_pick_category,
    admin_product_card,
    admin_product_list,
    admin_stats_kb,
    cancel_kb,
)

router = Router(name="admin")
log = logging.getLogger(__name__)


class AddProduct(StatesGroup):
    category = State()
    new_category = State()
    title = State()
    description = State()
    price = State()
    stock = State()
    delivery = State()
    photo = State()


class EditField(StatesGroup):
    price = State()
    token_price = State()
    stock = State()
    delivery = State()
    photo = State()


class DirectMessage(StatesGroup):
    text = State()


def _is_admin(event: Message | CallbackQuery, cfg: Config) -> bool:
    user = event.from_user
    return user is not None and cfg.is_admin(user)


def _slugify(raw: str) -> str:
    ascii_only = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    if len(ascii_only) >= 2:
        return ascii_only[:32]
    return f"cat-{secrets.token_hex(3)}"


def _parse_int(raw: str) -> int | None:
    try:
        return int(raw.strip())
    except ValueError:
        return None


# ---------------- вход ----------------
@router.message(Command("panel"))
async def cmd_panel(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    await state.clear()
    await roles.bind_owner(cfg, repo, message.from_user)
    stats = await repo.stats()
    await message.answer(texts.admin_panel(stats), reply_markup=admin_menu())


@router.callback_query(F.data == "adm")
async def cb_admin(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    if call.message is None:
        await call.answer()
        return
    await state.clear()
    if call.from_user is not None:
        await roles.bind_owner(cfg, repo, call.from_user)
    stats = await repo.stats()
    await call.message.edit_text(texts.admin_panel(stats), reply_markup=admin_menu())
    await call.answer()


@router.callback_query(F.data == "adm:stats")
async def cb_stats(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    stats = await repo.stats()
    await call.message.edit_text(texts.admin_panel(stats), reply_markup=admin_stats_kb())
    await call.answer()


# ---------------- список товаров ----------------
@router.callback_query(F.data == "adm:prods")
async def cb_prods(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    items = await repo.products(active_only=False)
    cats = {c.slug: c.title for c in await repo.categories()}
    await call.message.edit_text(
        texts.admin_products(items, cats), reply_markup=admin_product_list(items, 0)
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:prods:"))
async def cb_prods_page(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None or call.data is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    page = _parse_int(call.data.split(":", 2)[2]) or 0
    items = await repo.products(active_only=False)
    cats = {c.slug: c.title for c in await repo.categories()}
    await call.message.edit_text(
        texts.admin_products(items, cats), reply_markup=admin_product_list(items, page)
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:p:"))
async def cb_prod_card(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None or call.data is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    p = await repo.product(pid)
    if p is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    cat = await repo.category(p.category_slug)
    await call.message.edit_text(
        texts.product_admin_card(p, cat.title if cat else p.category_slug),
        reply_markup=admin_product_card(p),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:toggle:"))
async def cb_toggle(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.data is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    active = await repo.toggle_product(pid)
    await call.answer("Виден в магазине" if active else "Скрыт")
    if isinstance(call.message, Message):
        p = await repo.product(pid)
        cat = await repo.category(p.category_slug) if p else None
        if p:
            await call.message.edit_text(
                texts.product_admin_card(p, cat.title if cat else p.category_slug),
                reply_markup=admin_product_card(p),
            )


@router.callback_query(F.data.startswith("adm:delete:"))
async def cb_delete_ask(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    p = await repo.product(pid)
    if p is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    await call.message.edit_text(
        f"🗑 Удалить <b>{p.title}</b> навсегда?\n\n"
        "Заказы и статистика сохранятся.",
        reply_markup=admin_delete_confirm(p),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:delete_yes:"))
async def cb_delete_yes(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.data is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await repo.delete_product(pid)
    await call.answer("Удалено")
    if call.message is not None:
        items = await repo.products(active_only=False)
        cats = {c.slug: c.title for c in await repo.categories()}
        await call.message.edit_text(
            texts.admin_products(items, cats), reply_markup=admin_product_list(items, 0)
        )


# ---------------- поля товара ----------------
@router.callback_query(F.data.startswith("adm:price:"))
async def cb_edit_price(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await state.set_state(EditField.price)
    await state.update_data(pid=pid)
    await call.message.edit_text(
        f"💎 Новая цена в звёздах для товара <code>#{pid}</code>.\n"
        "Пришли целое число.",
        reply_markup=cancel_kb(f"adm:p:{pid}"),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:tprice:"))
async def cb_edit_token_price(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    p = await repo.product(pid)
    if p is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    await state.set_state(EditField.token_price)
    await state.update_data(pid=pid)
    await call.message.edit_text(
        texts.ask_token_price(
            p.title, p.price_tokens, p.price_stars * currency.TOKEN_RATE
        ),
        reply_markup=cancel_kb(f"adm:p:{pid}"),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:stock:"))
async def cb_edit_stock(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await state.set_state(EditField.stock)
    await state.update_data(pid=pid)
    await call.message.edit_text(
        f"📦 Новое количество для <code>#{pid}</code>.\n"
        "Целое число или <code>-1</code> для безлимита.",
        reply_markup=cancel_kb(f"adm:p:{pid}"),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:deliv:"))
async def cb_edit_delivery(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await state.set_state(EditField.delivery)
    await state.update_data(pid=pid)
    await call.message.edit_text(
        f"🎁 Текст выдачи для <code>#{pid}</code>.\n"
        "Уйдёт покупателю после оплаты.",
        reply_markup=cancel_kb(f"adm:p:{pid}"),
    )
    await call.answer()


@router.message(StateFilter(EditField.price))
async def set_price(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = _parse_int(message.text or "")
    if value is None or value < 1:
        await message.answer(texts.BAD_NUMBER)
        return
    data = await state.get_data()
    pid = int(data.get("pid", 0))
    await repo.set_price(pid, value)
    await state.clear()
    p = await repo.product(pid)
    if p is None:
        await message.answer("Товар не найден.")
        return
    cat = await repo.category(p.category_slug)
    await message.answer(
        texts.product_admin_card(p, cat.title if cat else p.category_slug),
        reply_markup=admin_product_card(p),
    )


@router.message(StateFilter(EditField.token_price))
async def set_token_price(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = _parse_int(message.text or "")
    if value is None or value < 0 or value > 10_000_000:
        await message.answer(texts.TOKEN_PRICE_BAD)
        return
    data = await state.get_data()
    pid = int(data.get("pid", 0))
    await repo.set_token_price(pid, value)
    await state.clear()
    p = await repo.product(pid)
    if p is None:
        await message.answer("Товар не найден.")
        return
    cat = await repo.category(p.category_slug)
    await message.answer(
        texts.product_admin_card(p, cat.title if cat else p.category_slug),
        reply_markup=admin_product_card(p),
    )


@router.message(StateFilter(EditField.stock))
async def set_stock(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = _parse_int(message.text or "")
    if value is None or value < -1:
        await message.answer(texts.BAD_NUMBER)
        return
    data = await state.get_data()
    pid = int(data.get("pid", 0))
    await repo.set_stock(pid, value)
    await state.clear()
    p = await repo.product(pid)
    if p is None:
        await message.answer("Товар не найден.")
        return
    cat = await repo.category(p.category_slug)
    await message.answer(
        texts.product_admin_card(p, cat.title if cat else p.category_slug),
        reply_markup=admin_product_card(p),
    )


@router.message(StateFilter(EditField.delivery))
async def set_delivery(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пустой текст не пойдёт. Пришли содержимое.")
        return
    data = await state.get_data()
    pid = int(data.get("pid", 0))
    await repo.set_delivery(pid, text)
    await state.clear()
    p = await repo.product(pid)
    if p is None:
        await message.answer("Товар не найден.")
        return
    cat = await repo.category(p.category_slug)
    await message.answer(
        texts.product_admin_card(p, cat.title if cat else p.category_slug),
        reply_markup=admin_product_card(p),
    )


# ---------------- добавление ----------------
@router.callback_query(F.data == "adm:add")
async def cb_add(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.set_state(AddProduct.category)
    cats = await repo.categories()
    await call.message.edit_text(texts.ASK_CATEGORY, reply_markup=admin_pick_category(cats))
    await call.answer()


@router.callback_query(F.data.startswith("adm:pick:"))
async def cb_add_pick(call: CallbackQuery, cfg: Config, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    slug = call.data.split(":", 2)[2]
    await state.set_state(AddProduct.title)
    await state.update_data(category=slug)
    await call.message.edit_text(texts.ASK_TITLE, reply_markup=cancel_kb())
    await call.answer()


@router.callback_query(F.data == "adm:newcat")
async def cb_newcat(call: CallbackQuery, cfg: Config, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.set_state(AddProduct.new_category)
    await call.message.edit_text(
        "🗂 Название нового раздела.\n"
        "Оно появится в меню магазина.\n"
        "<i>Пример: Steam аккаунты</i>",
        reply_markup=cancel_kb(),
    )
    await call.answer()


@router.message(StateFilter(AddProduct.new_category))
async def on_newcat(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    title = (message.text or "").strip()
    if len(title) < 2:
        await message.answer("Слишком коротко. Назови раздел.")
        return
    slug = _slugify(title)
    await repo.add_category(slug, title)
    await state.set_state(AddProduct.title)
    await state.update_data(category=slug)
    await message.answer(
        f"Раздел «{title}» создан.\n\n{texts.ASK_TITLE}", reply_markup=cancel_kb()
    )


@router.message(StateFilter(AddProduct.title))
async def on_title(message: Message, cfg: Config, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 60:
        await message.answer("Нужно от 2 до 60 символов.")
        return
    await state.update_data(title=title)
    await state.set_state(AddProduct.description)
    await message.answer(texts.ASK_DESCRIPTION, reply_markup=cancel_kb())


@router.message(StateFilter(AddProduct.description))
async def on_description(message: Message, cfg: Config, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    text = (message.text or "").strip()
    await state.update_data(description="" if text in {"", "-"} else text[:600])
    await state.set_state(AddProduct.price)
    await message.answer(texts.ASK_PRICE, reply_markup=cancel_kb())


@router.message(StateFilter(AddProduct.price))
async def on_price(message: Message, cfg: Config, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = _parse_int(message.text or "")
    if value is None or value < 1:
        await message.answer(texts.BAD_NUMBER)
        return
    await state.update_data(price=value)
    await state.set_state(AddProduct.stock)
    await message.answer(texts.ASK_STOCK, reply_markup=cancel_kb())


@router.message(StateFilter(AddProduct.stock))
async def on_stock(message: Message, cfg: Config, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    value = _parse_int(message.text or "")
    if value is None or value < -1:
        await message.answer(texts.BAD_NUMBER)
        return
    await state.update_data(stock=value)
    await state.set_state(AddProduct.delivery)
    await message.answer(texts.ASK_DELIVERY, reply_markup=cancel_kb())


@router.message(StateFilter(AddProduct.delivery))
async def on_delivery(message: Message, cfg: Config, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пусто. Пришли текст выдачи.")
        return
    await state.update_data(delivery=text)
    await state.set_state(AddProduct.photo)
    await message.answer(texts.ASK_PHOTO, reply_markup=cancel_kb())


@router.message(StateFilter(AddProduct.photo), F.photo)
async def on_photo_add(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    photo_id = message.photo[-1].file_id if message.photo else ""
    await _finish_add(message, repo, state, photo_id)


@router.message(StateFilter(AddProduct.photo))
async def on_photo_skip(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    if (message.text or "").strip() != "-":
        await message.answer(
            "Пришли фото или «-», чтобы пропустить.", reply_markup=cancel_kb()
        )
        return
    await _finish_add(message, repo, state, "")


async def _finish_add(
    message: Message, repo: Repo, state: FSMContext, photo_id: str
) -> None:
    data = await state.get_data()
    await state.clear()

    pid = await repo.add_product(
        category_slug=str(data.get("category", "pubg")),
        title=str(data.get("title", "Без названия")),
        description=str(data.get("description", "")),
        price_stars=int(data.get("price", 1)),
        stock=int(data.get("stock", -1)),
        delivery=str(data.get("delivery", "")),
        photo_id=photo_id,
    )
    p = await repo.product(pid)
    cat = await repo.category(p.category_slug) if p else None
    if p is None:
        await message.answer("Не смог создать товар. Смотри логи.")
        return
    text = f"✅ Товар <code>#{pid}</code> добавлен.\n\n" + texts.product_admin_card(
        p, cat.title if cat else p.category_slug
    )
    kb = admin_product_card(p)
    if photo_id:
        await message.answer_photo(photo=photo_id, caption=text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)
    log.info("admin %s added product %s", message.from_user.id if message.from_user else "?", pid)


# ---------------- отмена и разделы ----------------
@router.callback_query(F.data == "adm:add_cancel")
async def cb_cancel(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    stats = await repo.stats()
    await call.message.edit_text(texts.admin_panel(stats), reply_markup=admin_menu())
    await call.answer(texts.CANCELLED)


@router.callback_query(F.data == "adm:cats")
async def cb_cats(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    cats = await repo.categories()
    await call.message.edit_text(
        "🗂 <b>Разделы магазина</b>\nВыбери, чтобы добавить товар внутрь.",
        reply_markup=admin_categories(cats),
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:cat:"))
async def cb_cat_view(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None or call.data is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    slug = call.data.split(":", 2)[2]
    cat = await repo.category(slug)
    if cat is None:
        await call.answer("Раздел не найден", show_alert=True)
        return
    items = await repo.products(slug, active_only=False)
    lines = [f"{cat.emoji} <b>{cat.title}</b>", texts.LINE]
    if not items:
        lines.append("Внутри пусто.")
    for p in items:
        lines.append(f"<code>#{p.id}</code> {p.title} — {p.price_stars} ⭐ · {p.stock_label}")
    await call.message.edit_text("\n".join(lines), reply_markup=admin_category_kb(slug))
    await call.answer()


# ---------------- фото товара ----------------
@router.callback_query(F.data.startswith("adm:photo:"))
async def cb_edit_photo(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    p = await repo.product(pid)
    if p is None:
        await call.answer("Товар не найден", show_alert=True)
        return
    await state.set_state(EditField.photo)
    await state.update_data(pid=pid)
    await call.message.reply(texts.ASK_EDIT_PHOTO, reply_markup=cancel_kb(f"adm:p:{pid}"))
    await call.answer()


@router.message(StateFilter(EditField.photo), F.photo)
async def set_photo(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    data = await state.get_data()
    pid = int(data.get("pid", 0))
    await repo.set_photo(pid, message.photo[-1].file_id if message.photo else "")
    await state.clear()
    await _send_admin_product(message, repo, pid)


@router.message(StateFilter(EditField.photo))
async def clear_photo(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    if (message.text or "").strip() != "-":
        await message.answer("Пришли фото или «-», чтобы убрать.", reply_markup=cancel_kb())
        return
    data = await state.get_data()
    pid = int(data.get("pid", 0))
    await repo.set_photo(pid, "")
    await state.clear()
    await _send_admin_product(message, repo, pid)


async def _send_admin_product(message: Message, repo: Repo, pid: int) -> None:
    p = await repo.product(pid)
    if p is None:
        await message.answer("Товар не найден.")
        return
    cat = await repo.category(p.category_slug)
    text = texts.product_admin_card(p, cat.title if cat else p.category_slug)
    kb = admin_product_card(p)
    if p.photo_id:
        await message.answer_photo(photo=p.photo_id, caption=text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


# ---------------- заказы ----------------
@router.callback_query(F.data == "adm:orders")
async def cb_orders(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    rows = await repo.orders_recent(20)
    items = []
    for r in rows:
        mark = "✅" if r["status"] == "paid" else "⏳"
        who = r["buyer_name"] or r["buyer_username"] or r["user_id"]
        label = f"{mark} #{r['id']} · {r['amount']}⭐ · {who}"
        items.append((int(r["id"]), label[:60]))
    await call.message.edit_text(
        texts.admin_orders_list(rows), reply_markup=admin_orders(items)
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:order:"))
async def cb_order(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    oid = _parse_int(call.data.split(":", 2)[2])
    if oid is None:
        await call.answer()
        return
    o = await repo.order_full(oid)
    if o is None:
        await call.answer("Заказ не найден", show_alert=True)
        return
    await call.message.edit_text(
        texts.admin_order_card(o),
        reply_markup=admin_order_card_view(oid, int(o["user_id"]), o.get("buyer_username")),
    )
    await call.answer()


# ---------------- покупатели ----------------
@router.callback_query(F.data == "adm:buyers")
async def cb_buyers(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    rows = await repo.buyers(20)
    items = []
    for r in rows:
        name = r["first_name"] or r["username"] or str(r["id"])
        label = f"👤 {name} · {r['orders_count']} зак."
        items.append((int(r["id"]), label[:60], r["username"]))
    await call.message.edit_text(
        texts.admin_buyers_list(rows), reply_markup=admin_buyers(items)
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:buyer:"))
async def cb_buyer(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    uid = _parse_int(call.data.split(":", 2)[2])
    if uid is None:
        await call.answer()
        return
    rows = await repo.buyers(500)
    user = next((r for r in rows if int(r["id"]) == uid), None)
    if user is None:
        user = {"id": uid, "username": None, "first_name": None, "last_seen": "—",
                "orders_count": 0, "spent": 0}
    orders = await repo.orders_of(uid, limit=10)
    await call.message.edit_text(
        texts.admin_buyer_card(user, orders, await repo.phone_of(uid)),
        reply_markup=admin_buyer_card(uid, user["username"]),
    )
    await call.answer()


# ---------------- регистрации ----------------
@router.callback_query(F.data == "adm:regs")
async def cb_regs(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    rows = await repo.registered(limit=40)
    total = await repo.registered_count()
    await call.message.edit_text(
        texts.admin_registered(rows, total), reply_markup=admin_menu()
    )
    await call.answer(f"С номером: {total}")


# ---------------- онлайн ----------------
@router.callback_query(F.data == "adm:online")
async def cb_online(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    rows = await repo.online(minutes=5, limit=30)
    stats = await repo.activity_stats()
    items = []
    for r in rows:
        name = r["first_name"] or r["username"] or str(r["id"])
        ago = int(r.get("minutes_ago") or 0)
        when = "сейчас" if ago <= 0 else f"{ago}м"
        items.append((int(r["id"]), f"🟢 {name} · {when}"[:60], r["username"]))
    await call.message.edit_text(
        texts.admin_online_list(rows, stats), reply_markup=admin_online(items)
    )
    await call.answer(f"Онлайн: {stats['online_5']}")


# ---------------- сообщение покупателю ----------------
@router.callback_query(F.data.startswith("adm:dm:"))
async def cb_dm(call: CallbackQuery, cfg: Config, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.data is None or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    uid = _parse_int(call.data.split(":", 2)[2])
    if uid is None:
        await call.answer()
        return
    await state.set_state(DirectMessage.text)
    await state.update_data(target=uid)
    await call.message.reply(texts.ASK_DM, reply_markup=cancel_kb("adm:dm_cancel"))
    await call.answer()


@router.callback_query(F.data == "adm:dm_cancel")
async def cb_dm_cancel(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if not _is_admin(call, cfg) or call.message is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    stats = await repo.stats()
    await call.message.edit_text(texts.admin_panel(stats), reply_markup=admin_menu())
    await call.answer("Отменено")


@router.message(StateFilter(DirectMessage.text))
async def send_dm(message: Message, cfg: Config, state: FSMContext) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пустое сообщение не отправлю.")
        return
    data = await state.get_data()
    target = int(data.get("target", 0))
    await state.clear()
    if target <= 0:
        await message.answer("Не понял, кому писать. Открой покупателя заново.")
        return
    try:
        await message.bot.send_message(target, text)
    except Exception as exc:  # noqa: BLE001 - причина важнее типа
        await message.answer(
            f"❌ Не доставил: <code>{type(exc).__name__}</code>\n"
            "Возможно, покупатель не начинал диалог или заблокировал бота."
        )
        log.warning("dm to %s failed: %s", target, exc)
        return
    await message.answer(f"✅ Отправлено покупателю <code>{target}</code>")


# ---------------- выгрузка для сайта ----------------
@router.message(Command("export"))
async def cmd_export(message: Message, cfg: Config, repo: Repo) -> None:
    if message.from_user is None or not cfg.is_admin(message.from_user):
        return
    rows = await repo.export_rows()
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "shop": cfg.shop_name,
        "products": rows,
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2)
    data = raw.encode("utf-8")

    await message.answer_document(
        BufferedInputFile(data, filename="products.json"),
        caption="📤 Выгрузка каталога для сайта.\n"
        "Положи файл в <code>docs/products.json</code> и запушь.",
    )
