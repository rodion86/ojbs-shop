"""Все тексты бота в одном месте. Правишь здесь - меняется весь интерфейс."""

from __future__ import annotations

from bot import contest, currency, wheel
from bot.config import Config
from bot.database import Product

LINE = "➖➖➖➖➖➖➖➖➖➖"
RULE = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄"


def _plural(n: int, one: str, few: str, many: str) -> str:
    count = abs(int(n)) % 100
    if 11 <= count <= 14:
        return many
    count %= 10
    if count == 1:
        return one
    if 2 <= count <= 4:
        return few
    return many


def main_menu(cfg: Config, balance: int | None = None) -> str:
    balance_line = (
        f"🪙 Баланс: <b>{currency.format_tokens(balance)}</b>\n"
        if balance is not None
        else ""
    )
    return (
        f"✨ <b>{cfg.shop_name.upper()}</b> ✨\n"
        f"<i>{cfg.tagline}</i>\n"
        f"{RULE}\n"
        f"{balance_line}"
        "🛍 <b>Каталог</b> — разделы кнопками ниже.\n"
        "💎 Цены в звёздах Telegram или 🪙 токенах (1 ⭐ = 2 🪙).\n"
        "⚡ Выдача сразу после оплаты.\n"
        f"{RULE}\n"
        f"🛟 Поддержка: {cfg.support}"
    )


def catalog(category_title: str, emoji: str, count: int) -> str:
    word = _plural(count, "позиция", "позиции", "позиций")
    return (
        f"{emoji} <b>{category_title}</b>\n"
        f"{RULE}\n"
        f"В разделе <b>{count}</b> {word}.\n"
        "Тапни по товару — откроется карточка с описанием."
    )


def product_card(p: Product) -> str:
    stock = "♾ без ограничений" if p.unlimited else f"{p.stock} шт."
    body = p.description.strip() or "<i>Описание не заполнено.</i>"
    return (
        f"🏷 <b>{p.title}</b>\n"
        f"{RULE}\n"
        f"{body}\n"
        f"{RULE}\n"
        f"💎 Цена: <b>{p.price_stars} ⭐</b>\n"
        f"🪙 Или: <b>{currency.format_tokens(p.token_price)}</b>\n"
        f"📦 Наличие: <b>{stock}</b>\n"
        "⚡ Выдача придёт этим же чатом сразу после оплаты."
    )


def out_of_stock(p: Product) -> str:
    return (
        f"😕 <b>{p.title}</b> закончился.\n\n"
        "Напиши в поддержку — привезём и добавим позицию."
    )


def invoice_description(p: Product) -> str:
    text = p.description.strip() or p.title
    return text[:255]


def delivery(p: Product, order_id: int, cfg: Config) -> str:
    body = p.delivery.strip() or "Администратор свяжется с тобой в течение 15 минут."
    return (
        "✅ <b>Оплата прошла</b>\n"
        f"{LINE}\n"
        f"🧾 Заказ <code>#{order_id}</code>\n"
        f"📦 Товар: <b>{p.title}</b>\n\n"
        f"{body}\n"
        f"{LINE}\n"
        f"🛟 Проблема с товаром — {cfg.support}\n"
        "Сохрани номер заказа, по нему ищу моментально."
    )


def paid_notice(order_id: int, title: str, stars: int) -> str:
    return (
        "💚 <b>Платёж принят</b>\n"
        f"{LINE}\n"
        f"Заказ <code>#{order_id}</code> · {title}\n"
        f"Списано: <b>{stars} ⭐</b>\n\n"
        "Выдача ниже 👇"
    )


def profile(
    name: str, user_id: int, paid: int, stars: int, balance: int = 0
) -> str:
    word = _plural(paid, "покупка", "покупки", "покупок")
    return (
        "👤 <b>Профиль</b>\n"
        f"{RULE}\n"
        f"🙋 Имя: <b>{name}</b>\n"
        f"🆔 ID: <code>{user_id}</code>\n"
        f"{RULE}\n"
        f"🪙 Баланс: <b>{currency.format_tokens(balance)}</b>\n"
        f"🧾 Покупок: <b>{paid}</b> {word}\n"
        f"⭐ Потрачено: <b>{stars}</b> звёзд"
    )


def history(rows: list[dict[str, object]]) -> str:
    if not rows:
        return (
            "🧾 <b>Мои покупки</b>\n"
            f"{RULE}\n"
            "Пока пусто.\n"
            "Загляни в каталог — там есть на что посмотреть."
        )
    chunks = ["🧾 <b>Мои покупки</b>", RULE]
    for r in rows:
        mark = "✅" if r["status"] == "paid" else "⏳"
        title = str(r["title"])
        if len(title) > 40:
            title = title[:39] + "…"
        when = str(r.get("created_at") or "")[:16]
        tail = f" · <i>{when}</i>" if when else ""
        tokens = int(r.get("tokens") or 0)
        if str(r.get("charge_id") or "") == "tokens" and tokens:
            price = currency.format_tokens(tokens)
        elif int(r["amount"]) == 0:
            price = "бонус 🎁"
        else:
            price = f"{r['amount']} ⭐"
        chunks.append(f"{mark} <code>#{r['id']}</code> {title} — <b>{price}</b>{tail}")
    return "\n".join(chunks)


def admin_panel(stats: dict[str, int]) -> str:
    return (
        "🛠 <b>Панель управления</b>\n"
        f"{LINE}\n"
        f"👥 Пользователей: <b>{stats['users']}</b>\n"
        f"🟢 Онлайн: <b>{stats.get('online_5', 0)}</b> за 5 мин · "
        f"{stats.get('online_60', 0)} за час\n"
        f"🧾 Заказов: <b>{stats['orders']}</b> · оплачено <b>{stats['paid']}</b>\n"
        f"⭐ Оборот: <b>{stats['stars']} ⭐</b>\n"
        f"🪙 На балансах: <b>{currency.format_tokens(stats.get('tokens', 0))}</b>\n"
        f"🎫 Обращений в работе: <b>{stats.get('tickets_open', 0)}</b>\n"
        f"📱 С номером: <b>{stats.get('registered', 0)}</b>\n"
        f"🧾 На проверке: <b>{stats.get('review', 0)}</b>\n"
        f"📦 Товаров: <b>{stats['products']}</b> · скрыто <b>{stats['hidden']}</b>\n"
        f"{LINE}\n"
        "Выбирай действие."
    )


def admin_products(products: list[Product], categories: dict[str, str]) -> str:
    if not products:
        return "📦 Товаров нет. Добавь первый — кнопка ниже."
    chunks = ["📦 <b>Товары</b>", LINE]
    for p in products:
        cat = categories.get(p.category_slug, p.category_slug)
        flag = "" if p.active else " (скрыт)"
        chunks.append(
            f"<code>#{p.id}</code> {p.title}{flag}\n"
            f"   {cat} · {p.price_stars} ⭐ · {p.stock_label}"
        )
    return "\n".join(chunks)


def product_admin_card(p: Product, cat_title: str) -> str:
    photo = "есть" if p.photo_id else "нет"
    return (
        f"<b>{p.title}</b> <code>#{p.id}</code>\n"
        f"{LINE}\n"
        f"Раздел: <b>{cat_title}</b>\n"
        f"Цена: <b>{p.price_stars} ⭐</b> · <b>{currency.format_tokens(p.token_price)}</b>"
        f"{' (авто)' if p.price_tokens <= 0 else ' (своя)'}\n"
        f"Наличие: <b>{p.stock_label}</b>\n"
        f"Статус: <b>{'виден' if p.active else 'скрыт'}</b>\n"
        f"Фото: <b>{photo}</b>\n\n"
        f"Описание:\n{p.description or '—'}\n\n"
        f"Выдача:\n<code>{p.delivery or '—'}</code>"
    )


def admin_orders_list(rows: list[dict[str, object]]) -> str:
    if not rows:
        return (
            "🧾 <b>Заказы</b>\n"
            f"{LINE}\n"
            "Пока ни одного. Как только пойдут продажи — всё будет здесь."
        )
    chunks = ["🧾 <b>Последние заказы</b>", LINE]
    for r in rows:
        mark = "✅" if r["status"] == "paid" else "⏳"
        who = r["buyer_name"] or r["buyer_username"] or str(r["user_id"])
        title = str(r["title"])
        if len(title) > 28:
            title = title[:27] + "…"
        charge = str(r.get("charge_id") or "")
        tokens = int(r.get("tokens") or 0)
        if charge == "tokens" and tokens:
            amount = currency.format_tokens(tokens)
        elif int(r["amount"]) == 0 and charge == "wheel":
            amount = "бонус 🎁"
        else:
            amount = f"{r['amount']} ⭐"
        chunks.append(
            f"{mark} <code>#{r['id']}</code> {title}\n"
            f"    {who} · {amount}"
        )
    return "\n".join(chunks)


def admin_online_list(rows: list[dict[str, object]], stats: dict[str, int]) -> str:
    head = (
        "🟢 <b>Онлайн</b>\n"
        f"{LINE}\n"
        f"За 5 минут: <b>{stats['online_5']}</b> · "
        f"за час: <b>{stats['online_60']}</b> · "
        f"за сутки: <b>{stats['online_1440']}</b>"
    )
    if not rows:
        return head + "\n\nСейчас в боте никого. Обнови чуть позже."
    lines = [head, "", "<b>Активны недавно:</b>"]
    for r in rows:
        name = r["first_name"] or r["username"] or str(r["id"])
        uname = f" @{r['username']}" if r["username"] else ""
        ago = int(r.get("minutes_ago") or 0)
        when = "только что" if ago <= 0 else f"{ago} мин назад"
        lines.append(f"• <b>{name}</b>{uname} — {when}")
    lines.append("")
    lines.append("<i>Тапни по имени, чтобы открыть чат.</i>")
    return "\n".join(lines)


def admin_order_card(o: dict[str, object]) -> str:
    paid = "✅ оплачен" if o["status"] == "paid" else f"⏳ {o['status']}"
    who = o.get("buyer_name") or "—"
    uname = f"@{o['buyer_username']}" if o.get("buyer_username") else "нет"
    tokens = int(o.get("tokens") or 0)
    charge = str(o.get("charge_id") or "")
    if charge == "tokens" and tokens:
        amount = f"<b>{currency.format_tokens(tokens)}</b> (токены)"
    elif int(o["amount"]) == 0 and charge == "wheel":
        amount = "<b>бонус 🎁</b> (барабан)"
    else:
        amount = f"<b>{o['amount']} ⭐</b>"
    return (
        f"🧾 <b>Заказ #{o['id']}</b>\n"
        f"{LINE}\n"
        f"Товар: <b>{o['title']}</b>\n"
        f"Сумма: {amount}\n"
        f"Статус: <b>{paid}</b>\n\n"
        f"Покупатель: <b>{who}</b>\n"
        f"Username: <b>{uname}</b>\n"
        f"ID: <code>{o['user_id']}</code>\n\n"
        f"Создан: {o.get('created_at') or '—'}\n"
        f"Оплачен: {o.get('paid_at') or '—'}"
    )


def admin_buyers_list(rows: list[dict[str, object]]) -> str:
    if not rows:
        return "👥 <b>Покупатели</b>\n" f"{LINE}\n" "Пока никто не заходил."
    chunks = ["👥 <b>Покупатели</b>", LINE, "Выбери, чтобы открыть чат."]
    for r in rows:
        name = r["first_name"] or r["username"] or str(r["id"])
        uname = f" @{r['username']}" if r["username"] else ""
        chunks.append(
            f"• <b>{name}</b>{uname} — {r['orders_count']} зак. · {r['spent']} ⭐ · "
            f"{currency.format_tokens(int(r.get('balance') or 0))}"
        )
    return "\n".join(chunks)


def admin_buyer_card(
    u: dict[str, object],
    orders: list[dict[str, object]],
    phone: str | None = None,
) -> str:
    uname = f"@{u['username']}" if u["username"] else "нет"
    lines = [
        f"👤 <b>{u['first_name'] or u['username'] or u['id']}</b>",
        LINE,
        f"Username: <b>{uname}</b>",
        f"ID: <code>{u['id']}</code>",
        f"Телефон: <code>{phone}</code>" if phone else "Телефон: не указан",
        f"🪙 Баланс: <b>{currency.format_tokens(int(u.get('balance') or 0))}</b>",
        f"Последний визит: {u['last_seen']}",
        "",
        "<b>Заказы:</b>",
    ]
    if not orders:
        lines.append("— пусто")
    for o in orders:
        mark = "✅" if o["status"] == "paid" else "⏳"
        tokens = int(o.get("tokens") or 0)
        if str(o.get("charge_id") or "") == "tokens" and tokens:
            price = currency.format_tokens(tokens)
        elif int(o["amount"]) == 0:
            price = "бонус 🎁" if str(o.get("charge_id") or "") == "wheel" else "0 ⭐"
        else:
            price = f"{o['amount']} ⭐"
        lines.append(f"{mark} <code>#{o['id']}</code> {o['title']} — {price}")
    return "\n".join(lines)


# --- FSM-шаги ---
ASK_CATEGORY = (
    "🗂 <b>Новый товар · шаг 1/6</b>\n"
    "Выбери раздел или введи название нового раздела."
)
ASK_TITLE = (
    "🏷 <b>Шаг 2/6</b>\n"
    "Название товара. До 60 символов.\n"
    "<i>Пример: PUBG Mobile · аккаунт с Conqueror</i>"
)
ASK_DESCRIPTION = (
    "📝 <b>Шаг 3/6</b>\n"
    "Описание: что внутри, состояние, привязки.\n"
    "<i>Можно пропустить — пришли «-».</i>"
)
ASK_PRICE = (
    "💎 <b>Шаг 4/6</b>\n"
    "Цена в звёздах Telegram. Целое число, от 1.\n"
    "<i>Пример: 250</i>"
)
ASK_STOCK = (
    "📦 <b>Шаг 5/6</b>\n"
    "Количество. Целое число или <code>-1</code> для безлимита.\n"
    "<i>Пример: 5</i>"
)
ASK_DELIVERY = (
    "🎁 <b>Шаг 6/7</b>\n"
    "Что получит покупатель после оплаты: логин/пароль, промокод, инструкция.\n"
    "<i>Пиши как есть, уйдёт в чат без изменений.</i>"
)
ASK_PHOTO = (
    "🖼 <b>Шаг 7/7</b>\n"
    "Пришли фото товара — оно будет в карточке в магазине.\n"
    "<i>Пропустить — пришли «-».</i>"
)
ASK_EDIT_PHOTO = (
    "🖼 Пришли новое фото товара.\n"
    "<i>Убрать фото — пришли «-».</i>"
)
ASK_DM = (
    "✉️ <b>Сообщение покупателю</b>\n"
    f"{LINE}\n"
    "Напиши текст — бот отправит его от своего имени."
)
ASK_EDIT_VALUE = "✏️ Пришли новое значение."
BAD_NUMBER = "❌ Нужно целое число. Попробуй ещё раз."
CANCELLED = "Отменено. Возврат в панель."
NOT_ADMIN = "⛔ Эта кнопка не для тебя."


# ---------------- регистрация ----------------
PHONE_BUTTON_TEXT = "📱 Отправить номер"

ASK_PHONE = (
    "📱 <b>Регистрация</b>\n"
    f"{LINE}\n"
    "Чтобы открыть магазин, поделись номером телефона — "
    "одна кнопка, вводить руками не нужно.\n\n"
    "<i>Номер видит только администрация. Он нужен, чтобы связаться с тобой, "
    "если что-то пойдёт не так с заказом.</i>"
)

NEED_PHONE = "📱 Сначала поделись номером — кнопка в чате ниже."

PHONE_SAVED = (
    "✅ <b>Готово, {phone}</b>\n"
    f"{LINE}\n"
    "Номер записан. Магазин открыт."
)


def admin_registered(rows: list[dict[str, object]], total: int) -> str:
    if not rows:
        return (
            "📱 <b>Регистрации</b>\n"
            f"{LINE}\n"
            "Пока никто не оставил номер."
        )
    lines = [
        "📱 <b>Регистрации</b>",
        LINE,
        f"Всего с номером: <b>{total}</b>",
        "",
    ]
    for r in rows:
        name = r.get("first_name") or "—"
        uname = f" @{r['username']}" if r.get("username") else ""
        lines.append(
            f"👤 <b>{name}</b>{uname} · <code>{r['phone']}</code>\n"
            f"    id <code>{r['id']}</code> · заказов {r.get('orders', 0)} · "
            f"{str(r.get('registered_at') or '—')[:16]}"
        )
    return "\n".join(lines)


# ---------------- обращения ----------------
STATUS_LABEL = {
    "open": "🆕 ждёт ответа",
    "taken": "🟡 в работе",
    "escalated": "🔔 у админов",
    "closed": "✅ закрыто",
}

ROLE_LABEL = {
    "buyer": "👤 Покупатель",
    "support": "🛟 Поддержка",
    "admin": "🛡 Администрация",
}

ASK_SUPPORT = (
    "✉️ <b>Обращение в поддержку</b>\n"
    f"{LINE}\n"
    "Опиши проблему одним сообщением: что купил, что не работает, "
    "что пришло после оплаты.\n\n"
    "<i>Дальше пишешь здесь, ответ придёт в этот же чат.</i>"
)

ASK_TICKET_MESSAGE = (
    "✍️ <b>Ответ покупателю</b>\n"
    f"{LINE}\n"
    "Напиши текст — бот доставит его в обращение.\n"
    "<i>Покупатель увидит только подпись роли, без твоего имени.</i>"
)

ASK_ROLE_TARGET = (
    "➕ <b>Кому дать роль</b>\n"
    f"{LINE}\n"
    "Перешли сюда любое сообщение от человека — узнаю id и ник.\n"
    "Или пришли <code>@ник</code> либо числовой id.\n\n"
    "<i>Роль можно снять в любой момент из списка.</i>"
)

ROLE_ADDED = (
    "✅ Роль <b>{role}</b> выдана.\n\n"
    "<i>Человек увидит кнопку панели при следующем открытии меню.</i>"
)

ROLE_TITLES = {
    "admin": "🛠 админ",
    "support": "🛟 поддержка",
    "seller": "🏪 продавец",
}

# ---------------- продавец ----------------
SELLER_HOME = (
    "🏪 <b>Кабинет продавца</b>\n"
    f"{LINE}\n"
    "Здесь только твои товары. Чужие не видно и не тронуть.\n\n"
    "<b>Новый товар уходит на проверку админу.</b> Пока не одобрят — "
    "в магазине его нет."
)

SELLER_PRODUCTS = (
    "📦 <b>Мои товары</b>\n"
    f"{LINE}\n"
    "🟢 в магазине · ⏳ на проверке · ⚫️ скрыт\n\n"
    "<i>Жми на товар, чтобы поменять цену, наличие, выдачу или удалить.</i>"
)

SELLER_EMPTY = (
    "📦 <b>Мои товары</b>\n"
    f"{LINE}\n"
    "Пока пусто. Первый товар — кнопка ниже, он уйдёт на проверку админу."
)

SELLER_STATUS = {
    "review": "⏳ На проверке — в магазине пока не виден",
    "active": "🟢 В магазине",
    "hidden": "⚫️ Скрыт админом",
}


def seller_card(p: object, owner_name: str = "ты") -> str:
    review = int(getattr(p, "review", 0) or 0)
    active = int(getattr(p, "active", 0) or 0)
    status = SELLER_STATUS["review" if review else ("active" if active else "hidden")]
    photo = "есть" if getattr(p, "photo_id", "") else "нет"
    return (
        f"🏷 <b>{p.title}</b> · <code>#{p.id}</code>\n"
        f"{LINE}\n"
        f"Статус: <b>{status}</b>\n"
        f"Раздел: <code>{p.category_slug}</code>\n"
        f"Цена: <b>{p.price_stars} ⭐</b> · <b>{currency.format_tokens(p.token_price)}</b>\n"
        f"Наличие: <b>{p.stock_label}</b>\n"
        f"Фото: {photo}\n"
        f"{LINE}\n"
        f"<i>{p.description[:300] if p.description else 'без описания'}</i>\n"
        f"{LINE}\n"
        f"<b>Выдача:</b>\n<code>{p.delivery[:500] or '—'}</code>"
    )


def seller_submitted(pid: int, title: str) -> str:
    return (
        f"⏳ <b>Отправлено на проверку</b>\n"
        f"{LINE}\n"
        f"<b>{title}</b> · <code>#{pid}</code>\n\n"
        "Админ получил уведомление. Как только одобрит — товар появится "
        "в магазине, а тебе придёт сообщение."
    )


def review_notice(product: object, owner: dict[str, object] | None) -> str:
    who = "неизвестно"
    if owner:
        uname = f" @{owner['username']}" if owner.get("username") else ""
        name = owner.get("first_name") or "—"
        who = f"{name}{uname} · id <code>{owner.get('id')}</code>"
    return (
        "🧾 <b>Новый товар на проверке</b>\n"
        f"{LINE}\n"
        f"Продавец: {who}\n\n"
        f"<b>{product.title}</b> · <code>#{product.id}</code>\n"
        f"Раздел: <code>{product.category_slug}</code>\n"
        f"Цена: <b>{product.price_stars} ⭐</b>\n"
        f"Наличие: <b>{product.stock_label}</b>\n"
        f"{LINE}\n"
        f"<i>{product.description[:250] if product.description else 'без описания'}</i>"
    )


def review_list(products: list[object]) -> str:
    if not products:
        return (
            "🧾 <b>На проверке</b>\n"
            f"{LINE}\n"
            "Очередь пуста. Всё одобрено."
        )
    chunks = [
        "🧾 <b>На проверке</b>",
        LINE,
        f"Ждут решения: <b>{len(products)}</b>",
        "",
    ]
    for p in products:
        chunks.append(f"⏳ <code>#{p.id}</code> {p.title} — {p.price_stars} ⭐")
    return "\n".join(chunks)


def review_card(product: object, owner: dict[str, object] | None) -> str:
    body = review_notice(product, owner)
    return body + "\n\n<i>Одобрить — товар уйдёт в магазин. Отклонить — удалится, продавцу придёт отказ.</i>"


def support_home(cfg: Config, ticket: dict[str, object] | None) -> str:
    head = (
        "🛟 <b>Поддержка</b>\n"
        f"{LINE}\n"
        "Пишешь здесь — отвечает живой человек из поддержки.\n"
        "Ответ придёт в этот чат.\n"
        f"{LINE}\n"
        f"Контакт: <b>{cfg.support}</b>"
    )
    if ticket is None:
        return head + "\n\n<i>Активных обращений нет.</i>"
    status = STATUS_LABEL.get(str(ticket["status"]), str(ticket["status"]))
    return (
        head
        + f"\n\nОбращение <b>#{ticket['id']}</b> · {status}\n"
        + "<i>Продолжай писать — сообщения попадут в это обращение.</i>"
    )


def ticket_created(ticket_id: int, text: str) -> str:
    return (
        f"🛟 <b>Обращение #{ticket_id} принято</b>\n"
        f"{LINE}\n"
        f"{text}\n"
        f"{LINE}\n"
        "Поддержка ответит в этом чате. Можно писать ещё — всё придёт туда же.\n"
        "<i>Ответ придёт без имени — только «Поддержка» или «Администрация».</i>"
    )


def ticket_closed(ticket_id: int) -> str:
    return (
        f"✅ Обращение <b>#{ticket_id}</b> закрыто.\n\n"
        "Нужна помощь снова — открой новое."
    )


def buyer_sees(author_role: str, text: str) -> str:
    """Что видит покупатель. Никаких имён — только роль."""
    label = ROLE_LABEL.get(author_role, "🛟 Поддержка")
    return f"{label}:\n{text}"


def staff_panel(stats: dict[str, int]) -> str:
    unread = stats.get("unread", 0)
    line = f"💬 Новых сообщений: <b>{unread}</b>\n" if unread else ""
    return (
        "🛟 <b>Панель поддержки</b>\n"
        f"{LINE}\n"
        f"{line}"
        f"🆕 Открытых: <b>{stats.get('open', 0)}</b>\n"
        f"🟡 В работе: <b>{stats.get('taken', 0)}</b>\n"
        f"🔔 У админов: <b>{stats.get('escalated', 0)}</b>\n"
        f"✅ Закрытых: <b>{stats.get('closed', 0)}</b>\n"
        f"{LINE}\n"
        "Берёшь обращение — оно уходит в работу на тебя."
    )


def ticket_list(rows: list[dict[str, object]], status: str) -> str:
    title = {
        "open": "🆕 Открытые обращения",
        "taken": "🟡 В работе",
        "escalated": "🔔 Переданы администрации",
        "closed": "✅ Закрытые",
    }.get(status, "🎫 Обращения")
    if not rows:
        return f"{title}\n{LINE}\nПусто."
    chunks = [title, LINE]
    for r in rows:
        who = r.get("buyer_name") or "—"
        uname = f" @{r['buyer_username']}" if r.get("buyer_username") else ""
        unread = int(r.get("unread") or 0)
        mark = f"💬{unread} " if unread else ""
        chunks.append(
            f"{mark}<code>#{r['id']}</code> {who}{uname} · "
            f"{r.get('messages', 0)} сообщ. · {str(r['updated_at'])[11:16]}"
        )
    chunks.append("")
    chunks.append("<i>Тапни, чтобы открыть.</i>")
    return "\n".join(chunks)


def ticket_card(
    ticket: dict[str, object],
    messages: list[dict[str, object]],
    *,
    viewer_role: str,
) -> str:
    status = STATUS_LABEL.get(str(ticket["status"]), str(ticket["status"]))
    name = ticket.get("buyer_name") or "—"
    uname = ticket.get("buyer_username")
    uname_line = f"@{uname}" if uname else "<i>ника нет</i>"
    head = (
        f"🎫 <b>Обращение #{ticket['id']}</b> · {status}\n"
        f"{LINE}\n"
        f"👤 <b>{name}</b> · {uname_line}\n"
        f"ID: <code>{ticket['user_id']}</code>\n"
        f"Создано: {ticket['created_at']}\n"
    )
    if ticket.get("taken_by"):
        head += f"В работе у: <code>{ticket['taken_by']}</code>\n"
    if int(ticket.get("unread") or 0) > 0:
        head += f"💬 Новых сообщений: <b>{ticket['unread']}</b>\n"
    if ticket.get("status") == "escalated":
        head += "🔔 <i>Вопрос передан администрации.</i>\n"

    body = [head, LINE, ""]
    if not messages:
        body.append("<i>Сообщений пока нет.</i>")
    for m in messages:
        role = str(m["author_role"])
        label = ROLE_LABEL.get(role, role)
        stamp = str(m["created_at"])[11:16]
        body.append(f"{label} · <i>{stamp}</i>\n{m['text']}")
        body.append("")
    if viewer_role == "support":
        body.append(
            "<i>Данные заказов поддержке недоступны. "
            "Проблема с товаром — передай админу.</i>"
        )
    return "\n".join(body)


def roles_list(items: list[dict[str, object]]) -> str:
    if not items:
        return (
            "👮 <b>Роли</b>\n"
            f"{LINE}\n"
            "Никого не назначено.\n"
            "<i>Владелец из конфига админ всегда, его сюда не обязательно.</i>"
        )
    chunks = [
        "👮 <b>Роли</b>",
        LINE,
        "🛠 админ · 🛟 поддержка · 🏪 продавец",
        "",
    ]
    for item in items:
        uname = item.get("username")
        who = f"@{uname}" if uname else f"id <code>{item.get('user_id')}</code>"
        role = ROLE_TITLES.get(str(item.get("role")), f"❔ {item.get('role')}")
        name = item.get("first_name")
        name_bit = f" · {name}" if name else ""
        chunks.append(f"{role} — {who}{name_bit}")
    chunks.append("")
    chunks.append(
        "<i>Поддержка видит только переписку и аккаунт покупателя. "
        "Продавец — только свои товары, новые уходят на проверку админу.</i>"
    )
    return "\n".join(chunks)


# ---------------- токены ----------------
def wallet_home(balance: int, topups: list[dict[str, object]] | None = None) -> str:
    chunks = [
        "🪙 <b>Токены</b>",
        RULE,
        f"Баланс: <b>{currency.format_tokens(balance)}</b>",
        f"Курс: <b>1 ⭐ = {currency.TOKEN_RATE} 🪙</b>",
        "",
        "Пополняй токены звёздами Telegram — зачислятся сразу.",
        "В магазине можно платить звёздами <b>или</b> токенами.",
        f"{RULE}",
        "💳 <b>Пополнить</b> — кнопки ниже или своя сумма.",
    ]
    if topups:
        chunks.append("")
        chunks.append("🧾 <b>Последние пополнения:</b>")
        for t in topups[:5]:
            when = str(t.get("paid_at") or t.get("created_at") or "")[:16]
            chunks.append(
                f"• <code>#{t['id']}</code> +{currency.format_tokens(int(t['tokens']))} "
                f"за {t['stars']} ⭐ · <i>{when}</i>"
            )
    return "\n".join(chunks)


def pack_label(stars: int) -> str:
    return f"{stars} ⭐ → {currency.format_tokens(currency.tokens_for_stars(stars))}"


def wallet_ask_stars(balance: int) -> str:
    return (
        "🪙 <b>Своя сумма пополнения</b>\n"
        f"{RULE}\n"
        f"Баланс: <b>{currency.format_tokens(balance)}</b>\n\n"
        f"Пришли число звёзд от <b>{currency.MIN_TOPUP_STARS}</b> "
        f"до <b>{currency.MAX_TOPUP_STARS}</b>.\n"
        f"На баланс упадёт <b>звёзды × {currency.TOKEN_RATE}</b> токенов.\n\n"
        "<i>Пример: 50 → 100 🪙</i>"
    )


WALLET_BAD_STARS = (
    f"❌ Нужно целое число звёзд от {currency.MIN_TOPUP_STARS} "
    f"до {currency.MAX_TOPUP_STARS}. Попробуй ещё раз."
)


def token_invoice_title(tokens: int) -> str:
    return f"Токены +{tokens} 🪙"


def token_invoice_description(stars: int, tokens: int) -> str:
    return (
        f"Пополнение внутреннего баланса: {tokens} токенов за {stars} звёзд. "
        f"Курс 1 ⭐ = {currency.TOKEN_RATE} 🪙. Токенами можно платить в магазине."
    )


def token_paid(order_id: int, stars: int, tokens: int, balance: int) -> str:
    return (
        "✅ <b>Токены зачислены</b>\n"
        f"{LINE}\n"
        f"🧾 Пополнение <code>#{order_id}</code>\n"
        f"💎 Списано: <b>{stars} ⭐</b>\n"
        f"🪙 Начислено: <b>+{currency.format_tokens(tokens)}</b>\n"
        f"{LINE}\n"
        f"Баланс: <b>{currency.format_tokens(balance)}</b>"
    )


def token_purchase_notice(
    order_id: int, title: str, tokens: int, balance: int
) -> str:
    return (
        "💚 <b>Оплачено токенами</b>\n"
        f"{LINE}\n"
        f"Заказ <code>#{order_id}</code> · {title}\n"
        f"Списано: <b>{currency.format_tokens(tokens)}</b>\n"
        f"Остаток: <b>{currency.format_tokens(balance)}</b>\n\n"
        "Выдача ниже 👇"
    )


def token_delivery(product: Product, order_id: int, cfg: Config) -> str:
    body = product.delivery.strip() or "Администратор свяжется с тобой в течение 15 минут."
    return (
        "✅ <b>Покупка за токены</b>\n"
        f"{LINE}\n"
        f"🧾 Заказ <code>#{order_id}</code>\n"
        f"📦 Товар: <b>{product.title}</b>\n\n"
        f"{body}\n"
        f"{LINE}\n"
        f"🛟 Проблема с товаром — {cfg.support}\n"
        "Сохрани номер заказа, по нему ищу моментально."
    )


def tokens_not_enough(balance: int, need: int) -> str:
    missing = currency.shortfall(balance, need)
    return (
        "🪙 <b>Не хватает токенов</b>\n"
        f"{RULE}\n"
        f"Баланс: <b>{currency.format_tokens(balance)}</b>\n"
        f"Нужно: <b>{currency.format_tokens(need)}</b>\n"
        f"Не хватает: <b>{currency.format_tokens(missing)}</b>\n\n"
        f"Пополнить можно в разделе 🪙 Токены (1 ⭐ = {currency.TOKEN_RATE} 🪙)."
    )


def tokens_granted(delta: int, balance: int) -> str:
    if delta > 0:
        head = f"🪙 <b>Токены начислены:</b> +{currency.format_tokens(delta)}"
    else:
        head = f"🪙 <b>Токены списаны:</b> −{currency.format_tokens(abs(delta))}"
    return (
        f"{head}\n"
        f"{LINE}\n"
        f"Баланс: <b>{currency.format_tokens(balance)}</b>"
    )


def admin_tokens(stats: dict[str, int], holders: list[dict[str, object]]) -> str:
    chunks = [
        "🪙 <b>Токены · статистика</b>",
        RULE,
        f"На балансах: <b>{currency.format_tokens(stats.get('balance', 0))}</b> "
        f"у <b>{stats.get('holders', 0)}</b> чел.",
        f"Куплено за звёзды: <b>{currency.format_tokens(stats.get('topup', 0))}</b> "
        f"({stats.get('stars', 0)} ⭐)",
        f"Выдано админами: <b>{currency.format_tokens(stats.get('admin', 0))}</b>",
        f"Потрачено в магазине: <b>{currency.format_tokens(stats.get('spent', 0))}</b>",
        RULE,
        "Пополнение для покупателей — в карточке покупателя кнопкой "
        "«🪙 Изменить баланс».",
    ]
    if holders:
        chunks.append("")
        chunks.append("🏆 <b>Топ балансов:</b>")
        for h in holders:
            name = h.get("first_name") or h.get("username") or str(h.get("id"))
            uname = f" @{h['username']}" if h.get("username") else ""
            chunks.append(
                f"• <b>{name}</b>{uname} — {currency.format_tokens(int(h['balance']))}"
            )
    return "\n".join(chunks)


def token_holders_kb_rows(holders: list[dict[str, object]]) -> list[tuple[int, str]]:
    """(user_id, подпись) для кнопок в разделе токенов."""
    out: list[tuple[int, str]] = []
    for h in holders:
        name = h.get("first_name") or h.get("username") or str(h.get("id"))
        label = f"🪙 {name} · {currency.format_tokens(int(h['balance']))}"
        out.append((int(h["id"]), label[:60]))
    return out


def ask_grant_amount(
    user_id: int, who: str, balance: int
) -> str:
    return (
        "🪙 <b>Изменить баланс</b>\n"
        f"{RULE}\n"
        f"Пользователь: <b>{who}</b> · <code>{user_id}</code>\n"
        f"Сейчас: <b>{currency.format_tokens(balance)}</b>\n\n"
        "Пришли сумму:\n"
        "• <code>100</code> — начислить 100 🪙\n"
        "• <code>-50</code> — списать 50 🪙\n\n"
        "<i>Пользователь получит уведомление о зачислении или списании.</i>"
    )


GRANT_BAD = (
    f"❌ Нужно целое число, не ноль. Например: <code>100</code> или <code>-50</code>.\n"
    f"Максимум за раз: {currency.format_tokens(currency.MAX_GRANT_TOKENS)}."
)

GRANT_NOT_ENOUGH = "❌ У пользователя не хватает токенов для списания столько."


def grant_done(who: str, delta: int, balance: int) -> str:
    sign = "начислено" if delta > 0 else "списано"
    return (
        f"✅ Готово: {sign} <b>{currency.format_tokens(abs(delta))}</b>\n"
        f"👤 {who}\n"
        f"🪙 Новый баланс: <b>{currency.format_tokens(balance)}</b>"
    )


def ask_token_price(title: str, current: int, auto: int) -> str:
    mode = "авто" if current <= 0 else "своя"
    shown = auto if current <= 0 else current
    return (
        "🪙 <b>Цена в токенах</b>\n"
        f"{RULE}\n"
        f"Товар: <b>{title}</b>\n"
        f"Сейчас: <b>{currency.format_tokens(shown)}</b> ({mode})\n\n"
        "Пришли целое число токенов от <b>1</b> до <b>10 000 000</b>.\n"
        "<code>0</code> — вернуть авто-цену (звёзды × "
        f"{currency.TOKEN_RATE} = {currency.format_tokens(auto)})."
    )


TOKEN_PRICE_BAD = (
    "❌ Нужно целое число от 0 до 10 000 000.\n"
    "0 — авто по курсу (звёзды × 2)."
)


# ---------------- барабан ----------------
WHEEL_TIER_LABELS = {
    "common": "🎁 обычный",
    "uncommon": "🎉 нечастый",
    "rare": "⭐ редкий",
    "epic": "🔥 эпический",
    "jackpot": "💎 джекпот",
}


def wheel_home(prizes: list[dict[str, object]], left_seconds: int) -> str:
    chunks = [
        "🎁 <b>Ежедневный барабан</b>",
        RULE,
        "Один бесплатный прокрут каждые <b>24 часа</b>.",
    ]
    if not prizes:
        chunks.append("")
        chunks.append("Барабан пока пустой — админ ещё не выставил призы.")
        return "\n".join(chunks)
    chunks.append("")
    chunks.append("🎯 <b>Призы и шансы:</b>")
    for p in prizes:
        emoji = str(p.get("emoji") or "🎁")
        share = float(p.get("share") or 0)
        tier = wheel.TIERS[wheel.tier_of(share)]["title"]
        chunks.append(
            f"{emoji} <b>{p['title']}</b> — <b>{wheel.format_percent(share)}</b> · {tier}"
        )
    chunks.append("")
    chunks.append("<i>Чем меньше шанс — тем красивее анимация выигрыша.</i>")
    chunks.append(RULE)
    if left_seconds > 0:
        chunks.append(
            f"⏳ Следующий прокрут через <b>{wheel.format_left(left_seconds)}</b>"
        )
    else:
        chunks.append("✅ Прокрут готов — жми кнопку ниже!")
    return "\n".join(chunks)


def wheel_result(product: Product, order_id: int, tier: str, chance: float) -> str:
    badge = str(wheel.TIERS[tier]["badge"])
    return (
        f"{badge}\n"
        f"{RULE}\n"
        f"🏆 Приз: <b>{product.title}</b>\n"
        f"🎯 Шанс: <b>{wheel.format_percent(chance)}</b> · "
        f"{WHEEL_TIER_LABELS.get(tier, tier)}\n"
        f"🧾 Заказ <code>#{order_id}</code>\n"
        f"{RULE}\n"
        "Выдача придёт следующим сообщением."
    )


def wheel_delivery(product: Product, order_id: int, cfg: Config) -> str:
    body = product.delivery.strip() or "Администратор свяжется с тобой в течение 15 минут."
    return (
        "🎁 <b>Приз из барабана</b>\n"
        f"{LINE}\n"
        f"🧾 Заказ <code>#{order_id}</code>\n"
        f"📦 Приз: <b>{product.title}</b>\n\n"
        f"{body}\n"
        f"{LINE}\n"
        f"🛟 Вопрос по призу — {cfg.support}"
    )


def wheel_admin(prizes: list[dict[str, object]]) -> str:
    head = ["🎁 <b>Барабан · настройка</b>", RULE]
    if not prizes:
        head.append(
            "Призов нет. Жми «Добавить приз» — выбери товар и задай процент."
        )
        return "\n".join(head)
    active = [p for p in prizes if int(p["active"])]
    total = sum(float(p["chance"]) for p in active)
    head.append(
        f"Активных призов: <b>{len(active)}</b> · "
        f"сумма шансов: <b>{wheel.format_percent(total)}</b>"
    )
    if active and abs(total - 100.0) > 0.01:
        head.append("<i>Сумма не 100% — шансы нормализуются автоматически.</i>")
    head.append("")
    for p in prizes:
        emoji = str(p.get("emoji") or "🎁")
        mark = "🟢" if int(p["active"]) else "⚫️"
        stock = int(p["stock"])
        if stock < 0:
            stock_txt = "♾"
        elif stock == 0:
            stock_txt = "нет в наличии"
        else:
            stock_txt = f"{stock} шт."
        pct = wheel.format_percent(float(p["chance"]))
        eff = ""
        if int(p["active"]) and total > 0:
            eff = f" → {wheel.format_percent(float(p['chance']) / total * 100)}"
        warn = ""
        if stock == 0:
            warn += " · ⚠️ нет в наличии"
        if not int(p.get("product_active", 1)):
            warn += " · 🙈 товар скрыт"
        head.append(
            f"{mark} <code>#{p['id']}</code> {emoji} <b>{p['title']}</b>\n"
            f"    шанс <b>{pct}</b>{eff} · наличие {stock_txt} · "
            f"товар <code>#{p['product_id']}</code>{warn}"
        )
    head.append("")
    head.append("<i>Чем меньше процент — тем эффектнее анимация при выигрыше.</i>")
    return "\n".join(head)


def wheel_admin_card(prize: dict[str, object], total: float) -> str:
    emoji = str(prize.get("emoji") or "🎁")
    active = int(prize["active"])
    chance = float(prize["chance"])
    share = wheel.effective_chance(chance, total) if active else 0.0
    tier = wheel.tier_of(share)
    tier_cfg = wheel.TIERS[tier]
    stock = int(prize["stock"])
    stock_txt = "♾ без ограничений" if stock < 0 else f"{stock} шт."
    status = "🟢 включён" if active else "⚫️ выключен"
    lines = [
        f"🎁 <b>Приз #{prize['id']}</b>",
        RULE,
        f"{emoji} Товар: <b>{prize['title']}</b> · <code>#{prize['product_id']}</code>",
        f"Статус: {status}",
        f"Шанс: <b>{wheel.format_percent(chance)}</b>",
        f"Реальный шанс: <b>{wheel.format_percent(share)}</b>" if active else "Реальный шанс: —",
        f"Анимация: {tier_cfg['title']} ({tier_cfg['frames']} кадров)",
        f"Наличие товара: <b>{stock_txt}</b>",
        f"{RULE}",
    ]
    if not int(prize.get("product_active", 1)):
        lines.append("🙈 Товар скрыт из магазина — как приз всё равно работает.")
    if stock == 0:
        lines.append("⚠️ Товар закончился — приз не выпадет, пока не появится наличие.")
    return "\n".join(lines)


WHEEL_PICK_PRODUCT = (
    "➕ <b>Приз в барабан · выбор товара</b>\n"
    f"{RULE}\n"
    "Выбери товар из магазина. Потом задашь процент выпадения.\n"
    "<i>♻️ — товар уже в барабане, процент заменится.</i>"
)

WHEEL_EMPTY_PRIZES = (
    "🎁 <b>Ежедневный барабан</b>\n"
    f"{RULE}\n"
    "Барабан пока пустой — админ ещё не выставил призы."
)

WHEEL_BAD_CHANCE = (
    "❌ Нужно число от <b>0.01</b> до <b>100</b>.\n"
    "Можно с точкой или запятой: <code>2.5</code> или <code>2,5</code>."
)


def wheel_ask_chance(title: str, current: float | None = None) -> str:
    cur = (
        f"\nСейчас: <b>{wheel.format_percent(current)}</b>"
        if current is not None
        else ""
    )
    return (
        "🎯 <b>Процент выпадения</b>\n"
        f"{RULE}\n"
        f"Товар: <b>{title}</b>{cur}\n\n"
        "Пришли число от <b>0.01</b> до <b>100</b>.\n\n"
        "<b>Анимация зависит от шанса:</b>\n"
        "• 50%+ — обычная\n"
        "• 25–50% — с искрами\n"
        "• 10–25% — редкая\n"
        "• 3–10% — эпическая\n"
        "• меньше 3% — 💎 джекпот"
    )


def new_ticket_notice(
    ticket: dict[str, object], text: str, *, escalated: bool = False
) -> str:
    name = ticket.get("buyer_name") or "—"
    uname = ticket.get("buyer_username")
    uname_line = f"@{uname}" if uname else "<i>ника нет</i>"
    head = "🔔 <b>Передано администрации</b>" if escalated else "🎫 <b>Новое обращение</b>"
    return (
        f"{head} <code>#{ticket['id']}</code>\n"
        f"{LINE}\n"
        f"👤 {name} · {uname_line} · <code>{ticket['user_id']}</code>\n"
        f"{LINE}\n"
        f"{text[:500]}"
    )


# ---------------- конкурс ----------------
def _contest_winners_block(winners: list[dict[str, object]] | None) -> list[str]:
    if not winners:
        return []
    out = ["", "🏆 <b>Прошлые победители:</b>"]
    for w in winners[:5]:
        name = contest.display_name(
            w.get("username"),  # type: ignore[arg-type]
            w.get("first_name"),  # type: ignore[arg-type]
            int(w.get("user_id") or 0),
        )
        prize = currency.format_tokens(int(w.get("prize_tokens") or 0))
        when = str(w.get("drawn_at") or "")[:16]
        tail = f" · <i>{when}</i>" if when else ""
        out.append(
            f"• 🥇 <b>{contest.escape(name)}</b> — {prize} · раунд #{w.get('round')}{tail}"
        )
    return out


def contest_home(
    prize_tokens: int,
    count: int,
    entered: bool,
    round_no: int,
    winners: list[dict[str, object]] | None = None,
) -> str:
    prize = currency.format_tokens(prize_tokens)
    ticket = (
        "🎫 Твой билет: <b>в игре ✅</b>"
        if entered
        else "🎫 Твой билет: <b>пока не взят</b>"
    )
    call_to_action = (
        "🍀 Ты уже в розыгрыше — жди случайного победителя!"
        if entered
        else "🎟 Жми «Участвовать» — билет бесплатный и даёт шанс на приз!"
    )
    chunks = [
        "🎉✨ <b>КОНКУРС</b> ✨🎉",
        f"🎆 <b>Приз: {prize}</b> 🎆",
        RULE,
        f"🗓 Раунд: <b>#{round_no}</b>",
        f"👥 Участников: <b>{count}</b>",
        ticket,
        RULE,
        "🎲 Победитель выбирается <b>случайно</b> среди всех билетов.",
        "Один билет на человека. Приз зачисляется на 🪙 баланс сразу.",
        RULE,
        call_to_action,
    ]
    chunks.extend(_contest_winners_block(winners))
    return "\n".join(chunks)


def contest_joining(step: int) -> str:
    emoji, caption, _ = contest.JOIN_STEPS[step % len(contest.JOIN_STEPS)]
    total = len(contest.JOIN_STEPS)
    bar = contest.progress_bar(step + 1, total, 8)
    suffix = "" if step >= total - 1 else "…"
    return (
        f"{emoji}✨ <b>{caption}{suffix}</b> ✨{emoji}\n"
        f"{RULE}\n"
        "🎟 🎊 🎉 🎊 🎟\n"
        f"{bar}\n"
        f"{RULE}\n"
        "<i>Твой билет летит в барабан конкурса…</i>"
    )


def contest_joined(
    name: str, prize_tokens: int, count: int, round_no: int
) -> str:
    prize = currency.format_tokens(prize_tokens)
    safe = contest.escape(name)
    bar = contest.progress_bar(min(count, 10), max(count, 10), 10)
    return (
        "🎉🎊 <b>ТЫ В РОЗЫГРЫШЕ!</b> 🎊🎉\n"
        f"{RULE}\n"
        f"🎟 Билет: <b>{safe}</b>\n"
        f"💎 Приз: <b>{prize}</b>\n"
        f"🗓 Раунд: <b>#{round_no}</b>\n"
        f"👥 Участников: <b>{count}</b>\n"
        f"{bar}\n"
        f"{RULE}\n"
        "🍀 Победитель выбирается случайно. Результат придёт в этот чат.\n\n"
        "<i>Один билет на человека — после розыгрыша откроется новый раунд.</i>"
    )


def contest_admin(
    prize_tokens: int,
    round_no: int,
    count: int,
    entries: list[dict[str, object]] | None = None,
    winners: list[dict[str, object]] | None = None,
) -> str:
    prize = currency.format_tokens(prize_tokens)
    chunks = [
        "🎉 <b>Конкурс · панель</b>",
        RULE,
        f"💎 Приз: <b>{prize}</b>",
        f"🗓 Раунд: <b>#{round_no}</b>",
        f"👥 Участников: <b>{count}</b>",
        RULE,
    ]
    if entries:
        chunks.append(f"<b>Билеты раунда #{round_no}:</b>")
        for i, e in enumerate(entries[:15], 1):
            name = contest.display_name(
                e.get("username"),  # type: ignore[arg-type]
                e.get("first_name"),  # type: ignore[arg-type]
                int(e.get("user_id") or 0),
            )
            chunks.append(
                f"{i}. <b>{contest.escape(name)}</b> · <code>{int(e.get('user_id') or 0)}</code>"
            )
        if count > 15:
            chunks.append(f"<i>…и ещё {count - 15}.</i>")
    else:
        chunks.append("Участников пока нет — жди, пока люди нажмут «Участвовать».")
    chunks.extend(_contest_winners_block(winners))
    chunks.extend(
        [
            "",
            "<i>Розыгрыш случайный. Победитель получает приз на баланс, "
            "после чего стартует новый раунд.</i>",
        ]
    )
    return "\n".join(chunks)


def contest_draw_confirm(prize_tokens: int, count: int) -> str:
    prize = currency.format_tokens(prize_tokens)
    return (
        "🎲 <b>Разыграть победителя?</b>\n"
        f"{RULE}\n"
        f"👥 Участников: <b>{count}</b>\n"
        f"💎 Приз: <b>{prize}</b>\n\n"
        "Случайный выбор среди всех билетов. Победитель сразу получит "
        "приз на 🪙 баланс и уведомление, а конкурс начнёт новый раунд."
    )


def contest_drawing(step: int) -> str:
    emoji, caption, _ = contest.DRAW_STEPS[step % len(contest.DRAW_STEPS)]
    total = len(contest.DRAW_STEPS)
    bar = contest.progress_bar(step + 1, total, 12)
    return (
        f"🎲 <b>Розыгрыш конкурса</b>\n"
        f"{RULE}\n"
        f"{emoji} <b>{caption}…</b> {emoji}\n"
        f"{bar}\n"
        f"{RULE}\n"
        "<i>Случайный выбор среди всех участников…</i>"
    )


def contest_winner(
    round_no: int,
    prize_tokens: int,
    winner_mention: str,
    count: int,
    new_balance: int,
) -> str:
    prize = currency.format_tokens(prize_tokens)
    return (
        f"🎆🏆 <b>ПОБЕДИТЕЛЬ РАУНДА #{round_no}</b> 🏆🎆\n"
        f"{LINE}\n"
        f"🥇 {winner_mention}\n"
        f"💎 Приз: <b>{prize}</b>\n"
        f"🎟 Билетов было: <b>{count}</b>\n"
        f"🪙 Новый баланс: <b>{currency.format_tokens(new_balance)}</b>\n"
        f"{LINE}\n"
        "🎉 Поздравляем! Следующий раунд уже открыт."
    )


def contest_win_notice(prize_tokens: int, round_no: int, balance: int) -> str:
    prize = currency.format_tokens(prize_tokens)
    return (
        "🎉🏆 <b>ТЫ ВЫИГРАЛ КОНКУРС!</b> 🏆🎉\n"
        f"{LINE}\n"
        f"💎 Приз: <b>{prize}</b>\n"
        f"🗓 Раунд: <b>#{round_no}</b>\n"
        f"🪙 Баланс: <b>{currency.format_tokens(balance)}</b>\n"
        f"{LINE}\n"
        "Приз уже зачислен на баланс. Поздравляем! 🎆"
    )


def contest_prize_ask(current: int) -> str:
    return (
        "✏️ <b>Приз конкурса</b>\n"
        f"{RULE}\n"
        f"Сейчас: <b>{currency.format_tokens(current)}</b>\n\n"
        f"Пришли целое число токенов от <b>{contest.MIN_PRIZE_TOKENS}</b> "
        f"до <b>{contest.MAX_PRIZE_TOKENS}</b>.\n"
        "<i>Пример: 1000</i>"
    )


CONTEST_PRIZE_BAD = (
    f"❌ Нужно целое число токенов от {contest.MIN_PRIZE_TOKENS} "
    f"до {contest.MAX_PRIZE_TOKENS}. Попробуй ещё раз."
)
