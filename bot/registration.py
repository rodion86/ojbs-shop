"""Регистрация по номеру телефона.

Покупатель не попадает в магазин, пока не поделится контактом.
Админы и поддержка проходят мимо — им регистрация не нужна.
Номер нужен, чтобы был канал связи, если в чат человек не вернулся.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, F, Router
from aiogram.types import (
    Message,
    ReplyKeyboardRemove,
    TelegramObject,
)

from bot import keyboards, texts
from bot.config import Config
from bot.database import Repo
from bot.roles import ADMIN, SELLER, SUPPORT

router = Router(name="registration")
log = logging.getLogger(__name__)

CACHE_TTL = 120.0
PROMPT_COOLDOWN = 30.0

# user_id -> момент, до которого человек считается зарегистрированным
_ALLOWED: dict[int, float] = {}
_PROMPTED: dict[int, float] = {}


def allow(user_id: int) -> None:
    """Отметить человеком с номером — вызывается после сохранения контакта."""
    _ALLOWED[user_id] = time.monotonic() + CACHE_TTL


def _allowed(user_id: int) -> bool:
    until = _ALLOWED.get(user_id)
    return until is not None and until > time.monotonic()


def _should_prompt(user_id: int) -> bool:
    now = time.monotonic()
    last = _PROMPTED.get(user_id)
    if last is not None and now - last < PROMPT_COOLDOWN:
        return False
    _PROMPTED[user_id] = now
    if len(_PROMPTED) > 5000:
        cutoff = now - PROMPT_COOLDOWN
        _PROMPTED.clear()
        _PROMPTED.update({k: v for k, v in _PROMPTED.items() if v > cutoff})
    return True


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[^\d+]", "", raw or "")
    if digits and not digits.startswith("+") and len(digits) == 11 and digits[0] == "8":
        digits = "+7" + digits[1:]
    elif digits and not digits.startswith("+") and len(digits) == 10:
        digits = "+" + digits
    return digits


class RegistrationMiddleware(BaseMiddleware):
    def __init__(self, cfg: Config, repo: Repo) -> None:
        self._cfg = cfg
        self._repo = repo

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None or user.is_bot:
            return await handler(event, data)

        # контакт пропускаем всегда — его обрабатывает хендлер ниже
        if getattr(event, "contact", None) is not None:
            return await handler(event, data)

        if self._cfg.is_admin(user):
            return await handler(event, data)

        if _allowed(user.id):
            return await handler(event, data)

        role = await self._repo.role_of(user.id, user.username)
        if role in {ADMIN, SUPPORT, SELLER}:
            allow(user.id)
            return await handler(event, data)

        if await self._repo.phone_of(user.id):
            allow(user.id)
            return await handler(event, data)

        if isinstance(event, Message) and _should_prompt(user.id):
            await event.answer(texts.ASK_PHONE, reply_markup=keyboards.phone_kb())
        elif not isinstance(event, Message):
            await event.answer(texts.NEED_PHONE, show_alert=True)
        return None


@router.message(F.contact)
async def on_contact(message: Message, cfg: Config, repo: Repo) -> None:
    if message.from_user is None or message.contact is None:
        return
    contact = message.contact
    if contact.user_id is not None and contact.user_id != message.from_user.id:
        await message.answer(
            "Это чужой контакт. Нужен твой собственный — кнопка ниже.",
            reply_markup=keyboards.phone_kb(),
        )
        return

    phone = normalize_phone(contact.phone_number)
    if len(re.sub(r"\D", "", phone)) < 10:
        await message.answer(
            "Номер не разобрал. Попробуй ещё раз через кнопку.",
            reply_markup=keyboards.phone_kb(),
        )
        return

    await repo.set_phone(
        message.from_user.id,
        phone,
        message.from_user.username,
        message.from_user.first_name,
    )
    allow(message.from_user.id)
    log.info("регистрация: %s %s", message.from_user.id, phone)

    text, kb = await _menu(cfg, repo, message.from_user)
    await message.answer(
        texts.PHONE_SAVED.format(phone=phone),
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(text, reply_markup=kb)


@router.message(F.text == texts.PHONE_BUTTON_TEXT)
async def on_phone_button(message: Message, cfg: Config, repo: Repo) -> None:
    """Если человек написал название кнопки вместо нажатия — напоминаем."""
    if message.from_user is None:
        return
    if await repo.phone_of(message.from_user.id):
        text, kb = await _menu(cfg, repo, message.from_user)
        await message.answer(text, reply_markup=kb)
        return
    await message.answer(texts.ASK_PHONE, reply_markup=keyboards.phone_kb())


async def _menu(cfg: Config, repo: Repo, user: Any) -> tuple[str, Any]:
    from bot.handlers.user import render_menu

    return await render_menu(cfg, repo, user)
