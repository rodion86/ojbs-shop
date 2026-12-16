"""Обращения покупателей и панель поддержки.

Покупатель жмёт «Поддержка» и пишет проблему — создаётся обращение.
Поддержка видит только переписку и аккаунт человека, данные заказов ей
закрыты. Если проблема не в продавце, а в товаре — обращение уходит админу.
Покупатель не видит, кто именно ответил: только роль.
"""

from __future__ import annotations

import logging
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from bot import roles, texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import (
    admin_menu,
    cancel_kb,
    role_pick_kb,
    roles_kb,
    staff_panel,
    support_home,
    ticket_card,
    ticket_list,
    ticket_open_kb,
)

router = Router(name="support")
log = logging.getLogger(__name__)


class SupportTicket(StatesGroup):
    text = State()


class StaffReply(StatesGroup):
    text = State()


class RoleTarget(StatesGroup):
    input = State()


def _open_button(ticket_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Открыть", callback_data=f"st:t:{ticket_id}")]
        ]
    )


def _int_tail(data: str | None) -> int | None:
    """Последний сегмент callback_data как число."""
    if not data:
        return None
    try:
        return int(data.split(":")[-1])
    except ValueError:
        return None


def _is_command(text: str) -> bool:
    return text.startswith("/")


async def _notify(
    bot: Any, ids: list[int], text: str, markup: InlineKeyboardMarkup | None = None
) -> None:
    for uid in ids:
        try:
            await bot.send_message(uid, text, reply_markup=markup)
        except Exception as exc:  # noqa: BLE001 - один заблокировавший не должен ломать рассылку
            log.warning("не доставил уведомление %s: %s", uid, exc)


async def _staff_ids(
    cfg: Config, repo: Repo, *, admins_only: bool = False
) -> list[int]:
    ids = set(cfg.admins)
    roles_filter = ("admin",) if admins_only else ("admin", "support")
    ids.update(await repo.staff_ids(roles_filter))
    return sorted(ids)


async def _audience(cfg: Config, repo: Repo, ticket: dict[str, object]) -> list[int]:
    """Кому слать сообщение покупателя.

    Не взято — всем. Взято — тому, кто взял, и админам: обращение не должно
    потеряться, если поддержка закрыла чат или ушла.
    """
    taken = ticket.get("taken_by")
    if taken:
        admins = set(await _staff_ids(cfg, repo, admins_only=True))
        return sorted(admins | {int(taken)})
    return await _staff_ids(cfg, repo)


async def _deliver_to_buyer(
    bot: Any, user_id: int, author_role: str, text: str
) -> bool:
    try:
        await bot.send_message(user_id, texts.buyer_sees(author_role, text))
        return True
    except Exception as exc:  # noqa: BLE001 - покупатель мог заблокировать бота
        log.warning("ответ покупателю %s не ушёл: %s", user_id, exc)
        return False


@router.message(Command("cancel"))
async def cmd_cancel(
    message: Message, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    """Общая отмена: работает и в админке, и в обращении."""
    if message.from_user is None:
        return
    await state.clear()
    role = await roles.role_of(cfg, repo, message.from_user)
    if role == roles.ADMIN:
        await message.answer(texts.CANCELLED)
        return
    ticket = await repo.active_ticket(message.from_user.id)
    ticket_id = int(ticket["id"]) if ticket else None
    await message.answer(
        "Отменено.",
        reply_markup=support_home(ticket_id, cfg.channel or None),
    )


# ---------------- сторона покупателя ----------------
@router.callback_query(F.data == "sup")
async def cb_support(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    ticket = await repo.active_ticket(call.from_user.id)
    ticket_id = int(ticket["id"]) if ticket else None
    await call.message.edit_text(
        texts.support_home(cfg, ticket),
        reply_markup=support_home(ticket_id, cfg.channel or None),
    )
    await call.answer()


@router.callback_query(F.data == "sup:new")
async def cb_support_new(
    call: CallbackQuery, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    ticket = await repo.active_ticket(call.from_user.id)
    if ticket is not None:
        await call.answer(f"Уже есть обращение #{ticket['id']}", show_alert=True)
        await state.clear()
        return
    await state.set_state(SupportTicket.text)
    await call.message.answer(texts.ASK_SUPPORT, reply_markup=cancel_kb("sup:cancel"))
    await call.answer()


@router.callback_query(F.data == "sup:cancel")
async def cb_support_cancel(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    await state.clear()
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    ticket = await repo.active_ticket(call.from_user.id)
    ticket_id = int(ticket["id"]) if ticket else None
    await call.message.edit_text(
        texts.support_home(cfg, ticket),
        reply_markup=support_home(ticket_id, cfg.channel or None),
    )
    await call.answer("Отменено")


@router.message(StateFilter(SupportTicket.text))
async def on_ticket_text(
    message: Message, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if message.from_user is None:
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Нужен текст. Опиши проблему сообщением.")
        return
    if _is_command(text):
        await message.answer("Это команда. Опиши проблему текстом или нажми /cancel.")
        return
    await state.clear()

    ticket = await repo.active_ticket(message.from_user.id)
    if ticket is None:
        ticket_id = await repo.create_ticket(message.from_user.id)
        await repo.touch_user(
            message.from_user.id, message.from_user.username, message.from_user.first_name
        )
        ticket = await repo.ticket(ticket_id)
        fresh = True
    else:
        ticket_id = int(ticket["id"])
        fresh = False

    await repo.add_ticket_message(ticket_id, message.from_user.id, "buyer", text)
    await message.answer(
        texts.ticket_created(ticket_id, text), reply_markup=ticket_open_kb(ticket_id)
    )

    if ticket is None:
        return
    if fresh:
        notice = texts.new_ticket_notice(ticket, text)
    else:
        notice = (
            f"💬 <b>Обращение #{ticket_id}</b> · новое сообщение\n"
            f"{texts.LINE}\n{text[:500]}"
        )
    await _notify(message.bot, await _audience(cfg, repo, ticket), notice, _open_button(ticket_id))


@router.callback_query(F.data == "sup:conv")
async def cb_support_conv(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    await state.clear()
    ticket = await repo.active_ticket(call.from_user.id)
    if ticket is None:
        await call.answer("Обращений нет", show_alert=True)
        return
    ticket_id = int(ticket["id"])
    msgs = await repo.ticket_messages(ticket_id, limit=30)
    lines = [f"🎫 <b>Обращение #{ticket_id}</b>", texts.LINE]
    for m in msgs:
        stamp = str(m["created_at"])[11:16]
        lines.append(str(texts.ROLE_LABEL.get(str(m["author_role"]), "—")) + f" · {stamp}")
        lines.append(str(m["text"]))
        lines.append("")
    await call.message.edit_text(
        "\n".join(lines), reply_markup=ticket_open_kb(ticket_id)
    )
    await call.answer()


@router.callback_query(F.data.startswith("sup:close:"))
async def cb_support_close(call: CallbackQuery, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    ticket_id = _int_tail(call.data)
    if ticket_id is None:
        await call.answer()
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is None or int(ticket["user_id"]) != call.from_user.id:
        await call.answer("Это не твоё обращение", show_alert=True)
        return
    await repo.close_ticket(ticket_id)
    await call.message.edit_text(
        texts.ticket_closed(ticket_id),
        reply_markup=support_home(None, None),
    )
    await call.answer("Закрыто")


# ---------------- панель поддержки ----------------
@router.callback_query(F.data == "st")
async def cb_staff(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not await roles.can_support(cfg, repo, call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await roles.bind_owner(cfg, repo, call.from_user)
    stats = await repo.ticket_stats()
    await call.message.edit_text(texts.staff_panel(stats), reply_markup=staff_panel(stats))
    await call.answer()


@router.callback_query(F.data.startswith("st:list:"))
async def cb_staff_list(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await roles.can_support(cfg, repo, call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    status = call.data.split(":", 2)[2]
    if status not in {"open", "taken", "escalated", "closed"}:
        await call.answer()
        return
    rows = await repo.tickets((status,), 20)
    items = []
    for r in rows:
        who = r.get("buyer_name") or r.get("buyer_username") or r["user_id"]
        items.append((int(r["id"]), f"#{r['id']} · {who}"[:60]))
    await call.message.edit_text(
        texts.ticket_list(rows, status), reply_markup=ticket_list(items, status)
    )
    await call.answer()


@router.callback_query(F.data.startswith("st:t:"))
async def cb_staff_ticket(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    role = await roles.role_of(cfg, repo, call.from_user)
    if role is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    ticket_id = _int_tail(call.data)
    if ticket_id is None:
        await call.answer()
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is None:
        await call.answer("Обращение не найдено", show_alert=True)
        return
    await repo.clear_unread(ticket_id)
    ticket = await repo.ticket(ticket_id) or ticket
    msgs = await repo.ticket_messages(ticket_id, limit=30)
    await call.message.edit_text(
        texts.ticket_card(ticket, msgs, viewer_role=role),
        reply_markup=ticket_card(ticket, is_admin=role == roles.ADMIN),
    )
    await call.answer()


@router.callback_query(F.data.startswith("st:take:"))
async def cb_staff_take(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    role = await roles.role_of(cfg, repo, call.from_user)
    if role is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    ticket_id = _int_tail(call.data)
    if ticket_id is None:
        await call.answer()
        return
    if not await repo.take_ticket(ticket_id, call.from_user.id):
        await call.answer("Уже взято кем-то другим", show_alert=True)
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is not None:
        msgs = await repo.ticket_messages(ticket_id, limit=30)
        await call.message.edit_text(
            texts.ticket_card(ticket, msgs, viewer_role=role),
            reply_markup=ticket_card(ticket, is_admin=role == roles.ADMIN),
        )
    await call.answer("Взял в работу")


@router.callback_query(F.data.startswith("st:esc:"))
async def cb_staff_escalate(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    role = await roles.role_of(cfg, repo, call.from_user)
    if role is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    ticket_id = _int_tail(call.data)
    if ticket_id is None:
        await call.answer()
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is None:
        await call.answer("Обращение не найдено", show_alert=True)
        return
    if not await repo.escalate_ticket(ticket_id):
        await call.answer("Уже передано", show_alert=True)
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is not None:
        msgs = await repo.ticket_messages(ticket_id, limit=30)
        await call.message.edit_text(
            texts.ticket_card(ticket, msgs, viewer_role=role),
            reply_markup=ticket_card(ticket, is_admin=role == roles.ADMIN),
        )
    admins = await _staff_ids(cfg, repo, admins_only=True)
    if ticket is not None:
        last = (await repo.ticket_messages(ticket_id, limit=1)) or [
            {"text": "без текста"}
        ]
        await _notify(
            call.bot,
            [uid for uid in admins if uid != call.from_user.id],
            texts.new_ticket_notice(ticket, str(last[-1]["text"]), escalated=True),
            _open_button(ticket_id),
        )
    await call.answer("Передал админам")


@router.callback_query(F.data.startswith("st:close:"))
async def cb_staff_close(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    role = await roles.role_of(cfg, repo, call.from_user)
    if role is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    ticket_id = _int_tail(call.data)
    if ticket_id is None:
        await call.answer()
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is None:
        await call.answer("Обращение не найдено", show_alert=True)
        return
    await repo.close_ticket(ticket_id)
    await _deliver_to_buyer(
        call.bot,
        int(ticket["user_id"]),
        role,
        f"Обращение #{ticket_id} закрыто. Если проблема осталась — напиши снова.",
    )
    ticket = await repo.ticket(ticket_id)
    if ticket is not None:
        msgs = await repo.ticket_messages(ticket_id, limit=30)
        await call.message.edit_text(
            texts.ticket_card(ticket, msgs, viewer_role=role),
            reply_markup=ticket_card(ticket, is_admin=role == roles.ADMIN),
        )
    await call.answer("Закрыто")


# ---------------- ответ поддержки ----------------
@router.callback_query(F.data.startswith("st:reply:"))
async def cb_staff_reply(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    role = await roles.role_of(cfg, repo, call.from_user)
    if role is None:
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    ticket_id = _int_tail(call.data)
    if ticket_id is None:
        await call.answer()
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is None:
        await call.answer("Обращение не найдено", show_alert=True)
        return
    await state.set_state(StaffReply.text)
    await state.update_data(ticket_id=ticket_id, role=role)
    label = "Поддержка" if role == roles.SUPPORT else "Администрация"
    await call.message.reply(
        texts.ASK_TICKET_MESSAGE.replace("подпись роли", f"«{label}»"),
        reply_markup=cancel_kb(f"st:t:{ticket_id}"),
    )
    await call.answer()


@router.message(StateFilter(StaffReply.text))
async def on_staff_reply(
    message: Message, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if message.from_user is None:
        return
    role = await roles.role_of(cfg, repo, message.from_user)
    if role is None:
        return
    data = await state.get_data()
    await state.clear()
    ticket_id = int(data.get("ticket_id", 0))
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пустой ответ не отправлю.")
        return
    if _is_command(text):
        await message.answer("Это команда. Напиши ответ текстом или нажми /cancel.")
        return
    ticket = await repo.ticket(ticket_id)
    if ticket is None:
        await message.answer("Обращение не найдено.")
        return
    await repo.add_ticket_message(ticket_id, message.from_user.id, role, text)
    await repo.clear_unread(ticket_id)
    ok = await _deliver_to_buyer(message.bot, int(ticket["user_id"]), role, text)
    await message.answer(
        f"✅ Доставлено в обращение #{ticket_id}" if ok
        else "⚠️ В обращение записал, но покупателю не дошло: бот заблокирован."
    )
    msgs = await repo.ticket_messages(ticket_id, limit=30)
    fresh = await repo.ticket(ticket_id) or ticket
    await message.answer(
        texts.ticket_card(fresh, msgs, viewer_role=role),
        reply_markup=ticket_card(fresh, is_admin=role == roles.ADMIN),
    )


# ---------------- роли ----------------
@router.callback_query(F.data == "adm:roles")
async def cb_roles(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not await roles.can_admin(cfg, repo, call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    items = await repo.staff_list()
    await call.message.edit_text(texts.roles_list(items), reply_markup=roles_kb(items))
    await call.answer()


@router.callback_query(F.data == "adm:role_add")
async def cb_role_add(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None:
        await call.answer()
        return
    if not await roles.can_admin(cfg, repo, call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    await state.set_state(RoleTarget.input)
    await call.message.edit_text(
        texts.ASK_ROLE_TARGET, reply_markup=cancel_kb("adm:roles")
    )
    await call.answer()


@router.message(StateFilter(RoleTarget.input))
async def on_role_target(
    message: Message, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if message.from_user is None:
        return
    if not await roles.can_admin(cfg, repo, message.from_user):
        return

    target_id: int | None = None
    target_username: str | None = None

    forwarded = getattr(message, "forward_from", None)
    if forwarded is not None:
        target_id = int(forwarded.id)
        target_username = getattr(forwarded, "username", None)
    else:
        raw = (message.text or "").strip()
        if raw.startswith("@"):
            target_username = raw[1:]
        else:
            digits = raw.replace("id", "").strip()
            if digits.isdigit():
                target_id = int(digits)

    if target_id is None and not target_username:
        await message.answer(
            "Не понял. Перешли сообщение человека или пришли @ник / числовой id.",
            reply_markup=cancel_kb("adm:roles"),
        )
        return

    await state.update_data(target_id=target_id, target_username=target_username)
    who = f"@{target_username}" if target_username else f"id {target_id}"
    await message.answer(
        f"Кому: <b>{who}</b>\nВыбери роль.", reply_markup=role_pick_kb()
    )


@router.callback_query(F.data.startswith("adm:role_set:"))
async def cb_role_set(
    call: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext
) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await roles.can_admin(cfg, repo, call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    role = call.data.split(":")[-1]
    if role not in {roles.ADMIN, roles.SUPPORT, roles.SELLER}:
        await call.answer()
        return
    data = await state.get_data()
    await state.clear()
    target_id = data.get("target_id")
    target_username = data.get("target_username")
    if target_id is None and not target_username:
        await call.answer("Потерял цель, начни заново", show_alert=True)
        return
    await repo.set_role(
        user_id=int(target_id) if target_id is not None else None,
        username=target_username,
        role=role,
        added_by=call.from_user.id,
    )
    if target_id is not None:
        if role == roles.ADMIN:
            cfg.extra_admins.add(int(target_id))
        else:
            cfg.extra_admins.discard(int(target_id))
    items = await repo.staff_list()
    await call.message.edit_text(
        texts.ROLE_ADDED.format(
            role={"admin": "админ", "support": "поддержка", "seller": "продавец"}.get(role, role)
        )
        + "\n\n"
        + texts.roles_list(items),
        reply_markup=roles_kb(items),
    )
    await call.answer("Выдано")


@router.callback_query(F.data.startswith("adm:role_del:"))
async def cb_role_del(call: CallbackQuery, cfg: Config, repo: Repo) -> None:
    if call.message is None or call.from_user is None or call.data is None:
        await call.answer()
        return
    if not await roles.can_admin(cfg, repo, call.from_user):
        await call.answer(texts.NOT_ADMIN, show_alert=True)
        return
    key = call.data.split(":", 2)[2]
    if key.startswith("u:"):
        try:
            if int(key[2:]) in cfg.admins:
                await call.answer("Это владелец из конфига", show_alert=True)
                return
        except ValueError:
            await call.answer()
            return
    removed = await repo.remove_role(key)
    if key.startswith("u:"):
        try:
            cfg.extra_admins.discard(int(key[2:]))
        except ValueError:
            pass
    items = await repo.staff_list()
    await call.message.edit_text(texts.roles_list(items), reply_markup=roles_kb(items))
    await call.answer("Роль снята" if removed else "Уже нет такой роли")


# ---------------- текст покупателя без обращения ----------------
@router.message(F.text & ~F.text.startswith("/"))
async def on_buyer_text(message: Message, cfg: Config, repo: Repo) -> None:
    """Сюда падают только те, кто не в сценарии и не в панели."""
    if message.from_user is None:
        return
    if await roles.can_support(cfg, repo, message.from_user):
        return
    ticket = await repo.active_ticket(message.from_user.id)
    if ticket is None:
        await message.answer(
            "Я бот магазина. Чтобы написать в поддержку — открой меню и нажми «🛟 Поддержка».",
            reply_markup=support_home(None, None),
        )
        return
    ticket_id = int(ticket["id"])
    text = (message.text or "").strip()
    if not text:
        return
    await repo.add_ticket_message(ticket_id, message.from_user.id, "buyer", text)
    await message.answer(f"📨 Принято в обращение #{ticket_id}.")
    await _notify(
        message.bot,
        await _audience(cfg, repo, ticket),
        f"💬 <b>Обращение #{ticket_id}</b> · новое сообщение\n"
        f"{texts.LINE}\n{text[:500]}",
        _open_button(ticket_id),
    )
