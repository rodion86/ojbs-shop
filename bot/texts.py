"""Все тексты бота в одном месте. Правишь здесь - меняется весь интерфейс."""

from __future__ import annotations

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


def main_menu(cfg: Config) -> str:
    return (
        f"✨ <b>{cfg.shop_name.upper()}</b> ✨\n"
        f"<i>{cfg.tagline}</i>\n"
        f"{RULE}\n"
        "🛍 <b>Каталог</b> — разделы кнопками ниже.\n"
        "💎 Цены в звёздах Telegram.\n"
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


def profile(name: str, user_id: int, paid: int, stars: int) -> str:
    word = _plural(paid, "покупка", "покупки", "покупок")
    return (
        "👤 <b>Профиль</b>\n"
        f"{RULE}\n"
        f"🙋 Имя: <b>{name}</b>\n"
        f"🆔 ID: <code>{user_id}</code>\n"
        f"{RULE}\n"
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
        chunks.append(f"{mark} <code>#{r['id']}</code> {title} — <b>{r['amount']} ⭐</b>{tail}")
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
        f"Цена: <b>{p.price_stars} ⭐</b>\n"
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
        chunks.append(
            f"{mark} <code>#{r['id']}</code> {title}\n"
            f"    {who} · {r['amount']} ⭐"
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
    return (
        f"🧾 <b>Заказ #{o['id']}</b>\n"
        f"{LINE}\n"
        f"Товар: <b>{o['title']}</b>\n"
        f"Сумма: <b>{o['amount']} ⭐</b>\n"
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
            f"• <b>{name}</b>{uname} — {r['orders_count']} зак. · {r['spent']} ⭐"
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
        f"Последний визит: {u['last_seen']}",
        "",
        "<b>Заказы:</b>",
    ]
    if not orders:
        lines.append("— пусто")
    for o in orders:
        mark = "✅" if o["status"] == "paid" else "⏳"
        lines.append(f"{mark} <code>#{o['id']}</code> {o['title']} — {o['amount']} ⭐")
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
        f"Цена: <b>{p.price_stars} ⭐</b>\n"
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
