"""Кабинет продавца и проверка товаров админом.

Продавец видит только свои позиции. Новый товар создаётся скрытым от витрины
(`review = 1`) и уходит админу на проверку: одобрил — товар в магазине,
отклонил — удалён, продавцу пришёл отказ. Чужие товары не открываются
и не правятся: владелец проверяется по `owner_id`.
"""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot import roles, texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import (
    admin_menu,
    admin_review_card,
    admin_review_list,
    cancel_kb,
    review_notice as review_notice_kb,
    seller_delete_confirm,
    seller_menu,
    seller_product_card,
    seller_product_list,
)

router = Router(name="seller")
log = logging.getLogger(__name__)


class SellerAdd(StatesGroup):
    category = State()
    title = State()
    description = State()
    price = State()
    stock = State()
    delivery = State()
    photo = State()


class SellerEdit(StatesGroup):
    price = State()
    stock = State()
    delivery = State()
    photo = State()


def _parse_int(raw: str) -> int | None:
    try:
        return int(raw.strip())
    except ValueError:
        return None


async def _seller(event: Message | CallbackQuery, cfg: Config, repo: Repo) -> bool:
    user = event.from_user
    if user is None:
        return False
    if cfg.is_admin(user):
        return True
    return await repo.role_of(user.id, user.username) == roles.SELLER


async def _linked_keyboard(categories: list) -> InlineKeyboardMarkup:
    """Выбор раздела для нового товара продавца."""
    from aiogram.types import InlineKeyboardButton as Btn
    from aiogram.types import InlineKeyboardMarkup as Kb

    rows = [
        [Btn(text=f"{c.emoji} {c.title}", callback_data=f"sl:pick:{c.slug}")]
        for c in categories
    ]
    rows.append([Btn(text="❌ Отмена", callback_data="sl")])
    return Kb(inline_keyboard=rows)


async def _admins(cfg: Config, repo: Repo) -> list[int]:
    ids = set(cfg.admins)
    ids.update(await repo.staff_ids(("admin",)))
    return sorted(ids)


async def _notify(bot: Bot, ids: list[int], text: str, markup: InlineKeyboardMarkup | None) -> None:
    for uid in ids:
        try:
            await bot.send_message(uid, text, reply_markup=markup)
        except Exception as exc:  # noqa: BLE001 - один заблокировавший не ломает рассылку
            log.warning("уведомление о товаре не ушло %s: %s", uid, exc)


async def _own_product(repo: Repo, pid: int, user_id: int) -> object | None:
    """Товар, если он принадлежит этому продавцу. Чужой вернёт None."""
    p = await repo.product(pid)
    if p is None or int(p.owner_id) != int(user_id):
        return None
    return p


async def _send_card(message: Message, repo: Repo, pid: int) -> None:
    p = await repo.product(pid)
    if p is None:
        await message.answer("Товар не найден.")
        return
    await message.answer(texts.seller_card(p), reply_markup=seller_product_card(p))


# ---------------- кабинет ----------------
@router.callback_query(F.data == "sl")
async def cb_seller(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    count = len(await repo.products_of(call.from_user.id))
    await call.message.edit_text(
        texts.SELLER_HOME + f"\n\nСвоих товаров: <b>{count}</b>",
        reply_markup=seller_menu(),
    )
    await call.answer()


@router.callback_query(F.data == "sl:my")
@router.callback_query(F.data.startswith("sl:my:"))
async def cb_seller_list(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    page = 0
    parts = call.data.split(":")
    if len(parts) == 3 and parts[2].isdigit():
        page = int(parts[2])
    items = await repo.products_of(call.from_user.id)
    text = texts.SELLER_PRODUCTS if items else texts.SELLER_EMPTY
    await call.message.edit_text(text, reply_markup=seller_product_list(items, page))
    await call.answer()


@router.callback_query(F.data.startswith("sl:p:"))
async def cb_seller_card(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    p = await _own_product(repo, pid, call.from_user.id)
    if p is None:
        await call.answer("Это не твой товар", show_alert=True)
        return
    await call.message.edit_text(texts.seller_card(p), reply_markup=seller_product_card(p))
    await call.answer()


# ---------------- новый товар ----------------
@router.callback_query(F.data == "sl:new")
async def cb_new(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.set_state(SellerAdd.category)
    cats = await repo.categories()
    await call.message.edit_text(
        "🗂 <b>Новый товар · шаг 1/6</b>\nВыбери раздел.",
        reply_markup=await _linked_keyboard(cats),
    )
    await call.answer()


@router.callback_query(StateFilter(SellerAdd.category), F.data.startswith("sl:pick:"))
async def cb_new_pick(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    slug = call.data.split(":", 2)[2]
    await state.set_state(SellerAdd.title)
    await state.update_data(category=slug)
    await call.message.edit_text(
        "🏷 <b>Шаг 2/6</b>\nНазвание товара, до 60 символов.",
        reply_markup=cancel_kb("sl"),
    )
    await call.answer()


@router.message(StateFilter(SellerAdd.title))
async def on_title(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 60:
        await message.answer("Нужно от 2 до 60 символов.")
        return
    await state.update_data(title=title)
    await state.set_state(SellerAdd.description)
    await message.answer(
        "📝 <b>Шаг 3/6</b>\nОписание: что внутри, состояние, привязки.\n"
        "<i>Можно пропустить — «-».</i>",
        reply_markup=cancel_kb("sl"),
    )


@router.message(StateFilter(SellerAdd.description))
async def on_description(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    text = (message.text or "").strip()
    await state.update_data(description="" if text in {"", "-"} else text[:600])
    await state.set_state(SellerAdd.price)
    await message.answer(
        "💎 <b>Шаг 4/6</b>\nЦена в звёздах. Целое число.",
        reply_markup=cancel_kb("sl"),
    )


@router.message(StateFilter(SellerAdd.price))
async def on_price(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    value = _parse_int(message.text or "")
    if value is None or value < 1:
        await message.answer(texts.BAD_NUMBER)
        return
    await state.update_data(price=value)
    await state.set_state(SellerAdd.stock)
    await message.answer(
        "📦 <b>Шаг 5/6</b>\nСколько штук. <code>-1</code> — без ограничений.",
        reply_markup=cancel_kb("sl"),
    )


@router.message(StateFilter(SellerAdd.stock))
async def on_stock(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    value = _parse_int(message.text or "")
    if value is None or value < -1:
        await message.answer(texts.BAD_NUMBER)
        return
    await state.update_data(stock=value)
    await state.set_state(SellerAdd.delivery)
    await message.answer(
        "🎁 <b>Шаг 6/6</b>\nТекст выдачи: что получит покупатель после оплаты.",
        reply_markup=cancel_kb("sl"),
    )


@router.message(StateFilter(SellerAdd.delivery))
async def on_delivery(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пусто. Пришли текст выдачи.")
        return
    await state.update_data(delivery=text)
    await state.set_state(SellerAdd.photo)
    await message.answer(
        "🖼 Фото товара — или «-», чтобы без картинки.",
        reply_markup=cancel_kb("sl"),
    )


@router.message(StateFilter(SellerAdd.photo), F.photo)
async def on_photo(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    await _finish_add(message, cfg, repo, state, message.photo[-1].file_id if message.photo else "")


@router.message(StateFilter(SellerAdd.photo))
async def on_photo_skip(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    if (message.text or "").strip() != "-":
        await message.answer("Пришли фото или «-».", reply_markup=cancel_kb("sl"))
        return
    await _finish_add(message, cfg, repo, state, "")


async def _finish_add(
    message: Message, cfg: Config, repo: Repo, state: FSMContext, photo_id: str
) -> None:
    assert message.from_user is not None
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
        owner_id=message.from_user.id,
        review=1,
    )
    p = await repo.product(pid)
    if p is None:
        await message.answer("Не смог создать товар. Смотри логи.")
        return
    await message.answer(texts.seller_submitted(pid, p.title), reply_markup=seller_menu())
    owner = {
        "id": message.from_user.id,
        "username": message.from_user.username,
        "first_name": message.from_user.first_name,
    }
    await _notify(
        message.bot,
        await _admins(cfg, repo),
        texts.review_notice(p, owner),
        review_notice_kb(pid),
    )
    log.info("seller %s создал товар %s на проверку", message.from_user.id, pid)


# ---------------- правка своих ----------------
async def _start_edit(
    call: CallbackQuery,
    repo: Repo,
    state: FSMContext,
    field: str,
    pid: int,
    ask: str,
    back: str,
) -> None:
    assert call.message is not None
    assert call.from_user is not None
    p = await _own_product(repo, pid, call.from_user.id)
    if p is None:
        await call.answer("Это не твой товар", show_alert=True)
        return
    await state.set_state(getattr(SellerEdit, field))
    await state.update_data(pid=pid)
    await call.message.edit_text(ask, reply_markup=cancel_kb(back))
    await call.answer()


@router.callback_query(F.data.startswith("sl:price:"))
async def cb_edit_price(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await _start_edit(
        call, repo, state, "price", pid,
        "💎 Новая цена в звёздах. Целое число.", f"sl:p:{pid}",
    )


@router.callback_query(F.data.startswith("sl:stock:"))
async def cb_edit_stock(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await _start_edit(
        call, repo, state, "stock", pid,
        "📦 Новое количество. <code>-1</code> — без ограничений.", f"sl:p:{pid}",
    )


@router.callback_query(F.data.startswith("sl:deliv:"))
async def cb_edit_delivery(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await _start_edit(
        call, repo, state, "delivery", pid,
        "🎁 Новый текст выдачи.", f"sl:p:{pid}",
    )


@router.callback_query(F.data.startswith("sl:photo:"))
async def cb_edit_photo(call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    await _start_edit(
        call, repo, state, "photo", pid,
        "🖼 Пришли фото или «-», чтобы убрать.", f"sl:p:{pid}",
    )


@router.message(StateFilter(SellerEdit.price))
async def set_price(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    value = _parse_int(message.text or "")
    if value is None or value < 1:
        await message.answer(texts.BAD_NUMBER)
        return
    pid = int((await state.get_data()).get("pid", 0))
    if await _own_product(repo, pid, message.from_user.id) is None:
        await state.clear()
        await message.answer("Это не твой товар.")
        return
    await repo.set_price(pid, value)
    await state.clear()
    await _send_card(message, repo, pid)


@router.message(StateFilter(SellerEdit.stock))
async def set_stock(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    value = _parse_int(message.text or "")
    if value is None or value < -1:
        await message.answer(texts.BAD_NUMBER)
        return
    pid = int((await state.get_data()).get("pid", 0))
    if await _own_product(repo, pid, message.from_user.id) is None:
        await state.clear()
        await message.answer("Это не твой товар.")
        return
    await repo.set_stock(pid, value)
    await state.clear()
    await _send_card(message, repo, pid)


@router.message(StateFilter(SellerEdit.delivery))
async def set_delivery(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пустой текст не пойдёт.")
        return
    pid = int((await state.get_data()).get("pid", 0))
    if await _own_product(repo, pid, message.from_user.id) is None:
        await state.clear()
        await message.answer("Это не твой товар.")
        return
    await repo.set_delivery(pid, text)
    await state.clear()
    await _send_card(message, repo, pid)


@router.message(StateFilter(SellerEdit.photo), F.photo)
async def set_photo(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    pid = int((await state.get_data()).get("pid", 0))
    if await _own_product(repo, pid, message.from_user.id) is None:
        await state.clear()
        await message.answer("Это не твой товар.")
        return
    await repo.set_photo(pid, message.photo[-1].file_id if message.photo else "")
    await state.clear()
    await _send_card(message, repo, pid)


@router.message(StateFilter(SellerEdit.photo))
async def clear_photo(message: Message, cfg: Config, repo: Repo, state: FSMContext) -> None:
    if message.from_user is None or not await _seller(message, cfg, repo):
        return
    if (message.text or "").strip() != "-":
        await message.answer("Пришли фото или «-».", reply_markup=cancel_kb())
        return
    pid = int((await state.get_data()).get("pid", 0))
    if await _own_product(repo, pid, message.from_user.id) is None:
        await state.clear()
        await message.answer("Это не твой товар.")
        return
    await repo.set_photo(pid, "")
    await state.clear()
    await _send_card(message, repo, pid)


# ---------------- удаление своих ----------------
@router.callback_query(F.data.startswith("sl:del:"))
async def cb_delete_ask(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    p = await _own_product(repo, pid, call.from_user.id)
    if p is None:
        await call.answer("Это не твой товар", show_alert=True)
        return
    await call.message.edit_text(
        f"🗑 Удалить <b>{p.title}</b> навсегда?",
        reply_markup=seller_delete_confirm(p),
    )
    await call.answer()


@router.callback_query(F.data.startswith("sl:del_yes:"))
async def cb_delete_yes(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await _seller(call, cfg, repo):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    pid = _parse_int(call.data.split(":", 2)[2])
    if pid is None:
        await call.answer()
        return
    if await _own_product(repo, pid, call.from_user.id) is None:
        await call.answer("Это не твой товар", show_alert=True)
        return
    await repo.delete_product(pid)
    await call.answer("Удалено")
    items = await repo.products_of(call.from_user.id)
    await call.message.edit_text(
        texts.SELLER_PRODUCTS if items else texts.SELLER_EMPTY,
        reply_markup=seller_product_list(items, 0),
    )


# ---------------- проверка админом ----------------
@router.callback_query(F.data == "adm:review")
async def cb_review(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not cfg.is_admin(call.from_user) and await repo.role_of(
        call.from_user.id, call.from_user.username
    ) != roles.ADMIN:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    items = await repo.products_pending()
    await call.message.edit_text(texts.review_list(items), reply_markup=admin_review_list(items))
    await call.answer(f"На проверке: {len(items)}")


@router.callback_query(F.data.startswith("adm:rev:"))
async def cb_review_card(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not cfg.is_admin(call.from_user) and await repo.role_of(
        call.from_user.id, call.from_user.username
    ) != roles.ADMIN:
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
    owner = await repo.user_card(int(p.owner_id)) if p.owner_id else None
    await call.message.edit_text(
        texts.review_card(p, owner), reply_markup=admin_review_card(p)
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm:rev_ok:"))
async def cb_review_ok(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not cfg.is_admin(call.from_user) and await repo.role_of(
        call.from_user.id, call.from_user.username
    ) != roles.ADMIN:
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
    await repo.set_review(pid, 0)
    await repo.set_active(pid, 1)
    if p.owner_id:
        try:
            await call.bot.send_message(
                int(p.owner_id),
                f"✅ <b>Товар одобрен</b>\n\n<b>{p.title}</b> · <code>#{pid}</code>\n"
                "Уже в магазине.",
            )
        except Exception as exc:  # noqa: BLE001 - продавец мог заблокировать бота
            log.warning("не сообщил продавцу %s: %s", p.owner_id, exc)
    items = await repo.products_pending()
    await call.message.edit_text(texts.review_list(items), reply_markup=admin_review_list(items))
    await call.answer("Одобрено")


@router.callback_query(F.data.startswith("adm:rev_no:"))
async def cb_review_no(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not cfg.is_admin(call.from_user) and await repo.role_of(
        call.from_user.id, call.from_user.username
    ) != roles.ADMIN:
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
    await repo.delete_product(pid)
    if p.owner_id:
        try:
            await call.bot.send_message(
                int(p.owner_id),
                f"❌ <b>Товар отклонён</b>\n\n<b>{p.title}</b> удалён из проверки.\n"
                "Исправь и добавь заново.",
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("не сообщил продавцу %s: %s", p.owner_id, exc)
    items = await repo.products_pending()
    await call.message.edit_text(texts.review_list(items), reply_markup=admin_review_list(items))
    await call.answer("Отклонено")


@router.callback_query(F.data == "adm:review_cancel")
async def cb_review_cancel(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not cfg.is_admin(call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    stats = await repo.stats()
    await call.message.edit_text(texts.admin_panel(stats), reply_markup=admin_menu())
    await call.answer()
