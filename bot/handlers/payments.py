"""Оплата звёздами Telegram. Pre-checkout + successful_payment."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import Message, PreCheckoutQuery

from bot import texts
from bot.config import Config
from bot.database import Repo
from bot.keyboards import back_menu

router = Router(name="payments")
log = logging.getLogger(__name__)


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery, repo: Repo) -> None:
    if query.currency != "XTR":
        await query.answer(ok=False, error_message="Оплата доступна только звёздами Telegram.")
        return

    order = await repo.order_by_payload(query.invoice_payload)
    if order is None:
        await query.answer(ok=False, error_message="Заказ не найден. Создай новый.")
        return
    if order["status"] != "pending":
        await query.answer(ok=False, error_message="Этот счёт уже оплачен или отменён.")
        return
    if int(order["amount"]) != query.total_amount:
        log.warning("amount mismatch order=%s db=%s tg=%s", order["id"], order["amount"], query.total_amount)
        await query.answer(ok=False, error_message="Сумма изменилась. Открой товар заново.")
        return

    product = await repo.product(int(order["product_id"]))
    if product is None or not product.active or not product.in_stock:
        await query.answer(ok=False, error_message="Товар закончился. Напиши в поддержку.")
        return

    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_paid(message: Message, repo: Repo, cfg: Config) -> None:
    sp = message.successful_payment
    if sp is None or message.from_user is None:
        return

    order = await repo.order_by_payload(sp.invoice_payload)
    if order is None:
        log.error("paid but order missing payload=%s", sp.invoice_payload)
        await message.answer(
            "⚠️ Оплата прошла, но заказ не найден в базе.\n"
            f"Напиши в поддержку {cfg.support} и приложи чек:\n"
            f"<code>{sp.telegram_payment_charge_id}</code>"
        )
        return

    order_id = int(order["id"])
    product_id = int(order["product_id"])

    first_time = await repo.mark_paid(order_id, sp.telegram_payment_charge_id)
    if not first_time:
        await message.answer(
            f"Этот заказ <code>#{order_id}</code> уже был обработан. "
            "Проверь историю покупок."
        )
        return

    await repo.take_one(product_id)

    product = await repo.product(product_id)
    if product is None:
        await message.answer(
            "⚠️ Товар удалён после оплаты.\n"
            f"Напиши в поддержку {cfg.support}, заказ <code>#{order_id}</code>."
        )
        log.error("product %s missing after paid order %s", product_id, order_id)
        return

    await message.answer(
        texts.paid_notice(order_id, product.title, int(order["amount"]))
    )
    await message.answer(
        texts.delivery(product, order_id, cfg),
        reply_markup=back_menu(),
    )
    log.info(
        "order %s paid by %s: %s stars, %s",
        order_id,
        message.from_user.id,
        order["amount"],
        product.title,
    )
