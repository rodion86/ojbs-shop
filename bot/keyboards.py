"""Инлайн-клавиатуры. Всё в одном месте, единый стиль."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton as Btn
from aiogram.types import InlineKeyboardMarkup as Kb
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from bot import contest, currency, wheel
from bot.database import Category, Product

PAGE_SIZE = 8


def _grid(rows: list[list[Btn]]) -> Kb:
    return Kb(inline_keyboard=rows)


def phone_kb() -> ReplyKeyboardMarkup:
    """Reply-клавиатура с запросом контакта. Показывается до регистрации."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Отправить номер", request_contact=True)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="Нажми кнопку ниже",
    )


def main_menu(
    categories: list[Category],
    counts: dict[str, int],
    *,
    is_admin: bool = False,
    is_support: bool = False,
    is_seller: bool = False,
) -> Kb:
    rows: list[list[Btn]] = []
    pair: list[Btn] = []
    for c in categories:
        n = counts.get(c.slug, 0)
        label = f"{c.emoji} {c.title}  ·  {n}" if n else f"{c.emoji} {c.title}"
        pair.append(Btn(text=label, callback_data=f"cat:{c.slug}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)

    rows.append(
        [
            Btn(
                text=f"🎉 Конкурс · {currency.format_tokens(contest.DEFAULT_PRIZE_TOKENS)}",
                callback_data="contest",
            )
        ]
    )
    rows.append(
        [
            Btn(text="🎁 Бонус-барабан", callback_data="wheel"),
            Btn(text="🪙 Токены", callback_data="wal"),
        ]
    )
    rows.append(
        [
            Btn(text="👤 Профиль", callback_data="prof"),
            Btn(text="🧾 Мои покупки", callback_data="hist"),
        ]
    )
    rows.append(
        [
            Btn(text="🛟 Поддержка", callback_data="sup"),
            Btn(text="🔄 Обновить", callback_data="menu"),
        ]
    )
    if is_admin:
        rows.append([Btn(text="🛠 Панель управления", callback_data="adm")])
    elif is_support:
        rows.append([Btn(text="🛟 Панель поддержки", callback_data="st")])
    elif is_seller:
        rows.append([Btn(text="🏪 Мои товары", callback_data="sl")])
    return _grid(rows)


def category_menu(slug: str) -> Kb:
    return _grid(
        [
            [Btn(text="◀️ К разделам", callback_data="cats")],
        ]
    )


def product_list(
    slug: str, products: list[Product], page: int, *, back: str = "cats"
) -> Kb:
    total_pages = max(1, (len(products) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    chunk = products[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    rows: list[list[Btn]] = []
    for p in chunk:
        mark = "🟢" if p.in_stock else "🔴"
        title = p.title if len(p.title) <= 32 else p.title[:31] + "…"
        rows.append(
            [
                Btn(
                    text=f"{mark} {title} · {p.price_stars} ⭐",
                    callback_data=f"p:{p.id}",
                )
            ]
        )

    nav: list[Btn] = []
    if page > 0:
        nav.append(Btn(text="⬅️ Назад", callback_data=f"pl:{slug}:{page - 1}"))
    nav.append(Btn(text=f"📄 {page + 1} / {total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(Btn(text="Дальше ➡️", callback_data=f"pl:{slug}:{page + 1}"))
    if nav:
        rows.append(nav)

    rows.append(
        [
            Btn(text="◀️ К разделам", callback_data=back),
            Btn(text="🏠 Меню", callback_data="menu"),
        ]
    )
    return _grid(rows)


def product_card(p: Product) -> Kb:
    rows: list[list[Btn]] = []
    if p.in_stock:
        rows.append([Btn(text=f"💎 Купить · {p.price_stars} ⭐", callback_data=f"b:{p.id}")])
        rows.append(
            [
                Btn(
                    text=f"🪙 Купить · {currency.format_tokens(p.token_price)}",
                    callback_data=f"tb:{p.id}",
                )
            ]
        )
    else:
        rows.append([Btn(text="🔴 Нет в наличии", callback_data="noop")])
    rows.append(
        [
            Btn(text="◀️ К разделу", callback_data=f"pl:{p.category_slug}:0"),
            Btn(text="🏠 Меню", callback_data="menu"),
        ]
    )
    return _grid(rows)


def back_menu() -> Kb:
    return _grid([[Btn(text="🏠 В меню", callback_data="menu")]])


def support_kb(channel: str | None) -> Kb:
    rows: list[list[Btn]] = []
    if channel:
        rows.append([Btn(text="📣 Наш канал", url=channel)])
    rows.append([Btn(text="🏠 В меню", callback_data="menu")])
    return _grid(rows)


# ---------------- админ ----------------
def admin_menu() -> Kb:
    return _grid(
        [
            [Btn(text="➕ Добавить товар", callback_data="adm:add")],
            [Btn(text="📦 Товары", callback_data="adm:prods"), Btn(text="📊 Статистика", callback_data="adm:stats")],
            [Btn(text="🧾 Заказы", callback_data="adm:orders"), Btn(text="👥 Покупатели", callback_data="adm:buyers")],
            [Btn(text="🎫 Обращения", callback_data="st"), Btn(text="👮 Роли", callback_data="adm:roles")],
            [Btn(text="🧾 На проверке", callback_data="adm:review")],
            [Btn(text="📱 Регистрации", callback_data="adm:regs"), Btn(text="🟢 Онлайн", callback_data="adm:online")],
            [Btn(text="🎉 Конкурс", callback_data="adm:contest"), Btn(text="🎁 Барабан", callback_data="adm:wheel")],
            [Btn(text="🪙 Токены", callback_data="adm:tokens"), Btn(text="🗂 Разделы", callback_data="adm:cats")],
            [Btn(text="🏠 Выйти в магазин", callback_data="menu")],
        ]
    )


def admin_online(items: list[tuple[int, str, str | None]]) -> Kb:
    """Кнопки по каждому, кто сейчас в боте."""
    rows = [
        [Btn(text=label, callback_data=f"adm:buyer:{uid}")]
        for uid, label, _username in items
    ]
    rows.append([Btn(text="🔄 Обновить", callback_data="adm:online")])
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def chat_kb(user_id: int, username: str | None) -> list[Btn]:
    """Кнопка, открывающая личный чат с покупателем."""
    if username:
        return [Btn(text="💬 Открыть чат", url=f"https://t.me/{username}")]
    return [Btn(text="💬 Открыть чат", url=f"tg://user?id={user_id}")]


def admin_orders(callbacks: list[tuple[int, str]], page: int = 0) -> Kb:
    rows = [[Btn(text=label, callback_data=f"adm:order:{oid}")] for oid, label in callbacks]
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_order_card(order_id: int, user_id: int, username: str | None) -> Kb:
    return _grid(
        [
            chat_kb(user_id, username),
            [Btn(text="✉️ Написать от бота", callback_data=f"adm:dm:{user_id}")],
            [Btn(text="◀️ К заказам", callback_data="adm:orders")],
        ]
    )


def admin_buyers(items: list[tuple[int, str, str | None]]) -> Kb:
    rows = []
    for uid, label, username in items:
        row = [Btn(text=label, callback_data=f"adm:buyer:{uid}")]
        rows.append(row)
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_buyer_card(user_id: int, username: str | None) -> Kb:
    return _grid(
        [
            chat_kb(user_id, username),
            [Btn(text="✉️ Написать от бота", callback_data=f"adm:dm:{user_id}")],
            [Btn(text="🪙 Изменить баланс", callback_data=f"adm:tok:{user_id}")],
            [Btn(text="◀️ К покупателям", callback_data="adm:buyers")],
        ]
    )


def admin_categories(categories: list[Category]) -> Kb:
    rows = [
        [Btn(text=f"{c.emoji} {c.title}", callback_data=f"adm:cat:{c.slug}")]
        for c in categories
    ]
    rows.append([Btn(text="➕ Новый раздел", callback_data="adm:newcat")])
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_product_list(products: list[Product], page: int = 0) -> Kb:
    total_pages = max(1, (len(products) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    chunk = products[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    rows: list[list[Btn]] = []
    for p in chunk:
        mark = "🟢" if p.active else "⚫️"
        rows.append(
            [
                Btn(
                    text=f"{mark} #{p.id} {p.title} — {p.price_stars} ⭐",
                    callback_data=f"adm:p:{p.id}",
                )
            ]
        )
    nav: list[Btn] = []
    if page > 0:
        nav.append(Btn(text="⬅️", callback_data=f"adm:prods:{page - 1}"))
    nav.append(Btn(text=f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(Btn(text="➡️", callback_data=f"adm:prods:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([Btn(text="➕ Добавить товар", callback_data="adm:add")])
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_product_card(p: Product) -> Kb:
    toggle = "🙈 Скрыть" if p.active else "👁 Показать"
    photo = "🖼 Заменить фото" if p.photo_id else "🖼 Добавить фото"
    return _grid(
        [
            [
                Btn(text="💎 Цена", callback_data=f"adm:price:{p.id}"),
                Btn(text="📦 Наличие", callback_data=f"adm:stock:{p.id}"),
            ],
            [Btn(text="🪙 Цена в токенах", callback_data=f"adm:tprice:{p.id}")],
            [Btn(text="🎁 Текст выдачи", callback_data=f"adm:deliv:{p.id}")],
            [Btn(text=photo, callback_data=f"adm:photo:{p.id}")],
            [Btn(text=toggle, callback_data=f"adm:toggle:{p.id}")],
            [Btn(text="🗑 Удалить", callback_data=f"adm:delete:{p.id}")],
            [Btn(text="◀️ К товарам", callback_data="adm:prods"), Btn(text="🛠 Панель", callback_data="adm")],
        ]
    )


def admin_delete_confirm(p: Product) -> Kb:
    return _grid(
        [
            [Btn(text="🗑 Да, удалить", callback_data=f"adm:delete_yes:{p.id}")],
            [Btn(text="◀️ Отмена", callback_data=f"adm:p:{p.id}")],
        ]
    )


def admin_pick_category(categories: list[Category]) -> Kb:
    rows = [
        [Btn(text=f"{c.emoji} {c.title}", callback_data=f"adm:pick:{c.slug}")]
        for c in categories
    ]
    rows.append([Btn(text="❌ Отменить", callback_data="adm:add_cancel")])
    return _grid(rows)


def admin_stats_kb() -> Kb:
    return _grid([[Btn(text="◀️ Назад", callback_data="adm")]])


def admin_category_kb(slug: str) -> Kb:
    return _grid(
        [
            [Btn(text="➕ Товар сюда", callback_data=f"adm:pick:{slug}")],
            [Btn(text="◀️ Назад", callback_data="adm:cats")],
        ]
    )


def cancel_kb(cb: str = "adm:add_cancel") -> Kb:
    return _grid([[Btn(text="❌ Отменить", callback_data=cb)]])


# ---------------- обращения покупателя ----------------
def support_home(ticket_id: int | None, channel: str | None = None) -> Kb:
    rows: list[list[Btn]] = []
    if ticket_id is None:
        rows.append([Btn(text="✉️ Написать в поддержку", callback_data="sup:new")])
    else:
        rows.append(
            [Btn(text=f"💬 Продолжить обращение #{ticket_id}", callback_data="sup:conv")]
        )
        rows.append([Btn(text="🔚 Закрыть обращение", callback_data=f"sup:close:{ticket_id}")])
    if channel:
        rows.append([Btn(text="📣 Наш канал", url=channel)])
    rows.append([Btn(text="🏠 В меню", callback_data="menu")])
    return _grid(rows)


def ticket_open_kb(ticket_id: int) -> Kb:
    return _grid(
        [
            [Btn(text="🔚 Закрыть обращение", callback_data=f"sup:close:{ticket_id}")],
            [Btn(text="🏠 В меню", callback_data="menu")],
        ]
    )


# ---------------- панель поддержки ----------------
def staff_panel(stats: dict[str, int]) -> Kb:
    unread = stats.get("unread", 0)
    first = f"💬 Новые · {unread}" if unread else "💬 Новых нет"
    return _grid(
        [
            [Btn(text=first, callback_data="st:list:open")],
            [
                Btn(text=f"🆕 Открытые · {stats.get('open', 0)}", callback_data="st:list:open"),
                Btn(text=f"🟡 В работе · {stats.get('taken', 0)}", callback_data="st:list:taken"),
            ],
            [
                Btn(text=f"🔔 К админам · {stats.get('escalated', 0)}", callback_data="st:list:escalated"),
            ],
            [Btn(text="✅ Закрытые", callback_data="st:list:closed")],
            [Btn(text="🔄 Обновить", callback_data="st")],
            [Btn(text="🏠 В меню", callback_data="menu")],
        ]
    )


def ticket_list(items: list[tuple[int, str]], status: str) -> Kb:
    rows = [[Btn(text=label, callback_data=f"st:t:{tid}")] for tid, label in items]
    rows.append([Btn(text="🔄 Обновить", callback_data=f"st:list:{status}")])
    rows.append([Btn(text="◀️ Назад", callback_data="st")])
    return _grid(rows)


def ticket_card(
    ticket: dict[str, object],
    *,
    is_admin: bool,
) -> Kb:
    tid = int(ticket["id"])
    status = str(ticket["status"])
    rows: list[list[Btn]] = []
    if status == "open":
        rows.append([Btn(text="✅ Взять в работу", callback_data=f"st:take:{tid}")])
    if status in {"open", "taken", "escalated"}:
        rows.append([Btn(text="✍️ Ответить", callback_data=f"st:reply:{tid}")])
    if status in {"open", "taken"} and not is_admin:
        rows.append([Btn(text="🔼 Передать админу", callback_data=f"st:esc:{tid}")])
    if is_admin:
        rows.append(
            [
                Btn(
                    text="👤 Карточка покупателя",
                    callback_data=f"adm:buyer:{int(ticket['user_id'])}",
                )
            ]
        )
    if status != "closed":
        rows.append([Btn(text="🔒 Закрыть", callback_data=f"st:close:{tid}")])
    rows.append([Btn(text="🔄 Обновить", callback_data=f"st:t:{tid}")])
    rows.append([Btn(text="◀️ К обращениям", callback_data="st")])
    return _grid(rows)


# ---------------- роли ----------------
def roles_kb(items: list[dict[str, object]]) -> Kb:
    rows: list[list[Btn]] = []
    for item in items:
        uid = item.get("user_id")
        uname = item.get("username")
        role = str(item.get("role"))
        mark = "🛠" if role == "admin" else "🛟"
        who = f"@{uname}" if uname else f"id {uid}"
        key = f"u:{uid}" if uid is not None else f"n:{uname}"
        rows.append(
            [
                Btn(text=f"{mark} {who}"[:36], callback_data="noop"),
                Btn(text="❌", callback_data=f"adm:role_del:{key}"),
            ]
        )
    rows.append([Btn(text="➕ Выдать роль", callback_data="adm:role_add")])
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def role_pick_kb() -> Kb:
    return _grid(
        [
            [Btn(text="🏪 Продавец", callback_data="adm:role_set:seller")],
            [Btn(text="🛟 Поддержка", callback_data="adm:role_set:support")],
            [Btn(text="🛠 Админ", callback_data="adm:role_set:admin")],
            [Btn(text="❌ Отменить", callback_data="adm:role_cancel")],
        ]
    )


# ---------------- продавец ----------------
def seller_menu() -> Kb:
    return _grid(
        [
            [Btn(text="➕ Добавить товар", callback_data="sl:new")],
            [Btn(text="📦 Мои товары", callback_data="sl:my")],
            [Btn(text="🏠 В магазин", callback_data="menu")],
        ]
    )


def seller_product_list(products: list[Product], page: int = 0) -> Kb:
    total_pages = max(1, (len(products) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    chunk = products[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    rows: list[list[Btn]] = []
    for p in chunk:
        if p.review:
            mark = "⏳"
        elif p.active:
            mark = "🟢"
        else:
            mark = "⚫️"
        rows.append(
            [
                Btn(
                    text=f"{mark} #{p.id} {p.title} — {p.price_stars} ⭐",
                    callback_data=f"sl:p:{p.id}",
                )
            ]
        )
    nav: list[Btn] = []
    if page > 0:
        nav.append(Btn(text="⬅️", callback_data=f"sl:my:{page - 1}"))
    nav.append(Btn(text=f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(Btn(text="➡️", callback_data=f"sl:my:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([Btn(text="➕ Добавить товар", callback_data="sl:new")])
    rows.append([Btn(text="◀️ Назад", callback_data="sl")])
    return _grid(rows)


def seller_product_card(p: Product) -> Kb:
    photo = "🖼 Заменить фото" if p.photo_id else "🖼 Добавить фото"
    return _grid(
        [
            [
                Btn(text="💎 Цена", callback_data=f"sl:price:{p.id}"),
                Btn(text="📦 Наличие", callback_data=f"sl:stock:{p.id}"),
            ],
            [Btn(text="🎁 Текст выдачи", callback_data=f"sl:deliv:{p.id}")],
            [Btn(text=photo, callback_data=f"sl:photo:{p.id}")],
            [Btn(text="🗑 Удалить", callback_data=f"sl:del:{p.id}")],
            [Btn(text="◀️ К товарам", callback_data="sl:my"), Btn(text="🏪 Панель", callback_data="sl")],
        ]
    )


def seller_delete_confirm(p: Product) -> Kb:
    return _grid(
        [
            [Btn(text="🗑 Да, удалить", callback_data=f"sl:del_yes:{p.id}")],
            [Btn(text="◀️ Отмена", callback_data=f"sl:p:{p.id}")],
        ]
    )


def admin_review_list(products: list[Product]) -> Kb:
    rows = [
        [
            Btn(
                text=f"⏳ #{p.id} {p.title} — {p.price_stars} ⭐",
                callback_data=f"adm:rev:{p.id}",
            )
        ]
        for p in products
    ]
    rows.append([Btn(text="🔄 Обновить", callback_data="adm:review")])
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_review_card(p: Product) -> Kb:
    return _grid(
        [
            [Btn(text="✅ Одобрить", callback_data=f"adm:rev_ok:{p.id}")],
            [Btn(text="❌ Отклонить", callback_data=f"adm:rev_no:{p.id}")],
            [Btn(text="◀️ К проверке", callback_data="adm:review")],
        ]
    )


def review_notice(pid: int) -> Kb:
    """Кнопки под уведомлением админу о новом товаре продавца."""
    return _grid(
        [
            [Btn(text="✅ Одобрить", callback_data=f"adm:rev_ok:{pid}")],
            [Btn(text="❌ Отклонить", callback_data=f"adm:rev_no:{pid}")],
            [Btn(text="🔍 Открыть проверку", callback_data=f"adm:rev:{pid}")],
        ]
    )


# ---------------- барабан ----------------
def wheel_kb(can_spin: bool, left_text: str = "") -> Kb:
    rows: list[list[Btn]] = []
    if can_spin:
        rows.append([Btn(text="🎰 Крутить барабан", callback_data="wheel:spin")])
    else:
        label = f"⏳ Через {left_text}" if left_text else "⏳ Следующий прокрут позже"
        rows.append([Btn(text=label, callback_data="wheel:spin")])
    rows.append(
        [
            Btn(text="🔄 Обновить", callback_data="wheel"),
            Btn(text="🏠 В меню", callback_data="menu"),
        ]
    )
    return _grid(rows)


def wheel_result_kb() -> Kb:
    return _grid(
        [
            [
                Btn(text="🎁 Барабан", callback_data="wheel"),
                Btn(text="🏠 В меню", callback_data="menu"),
            ]
        ]
    )


def admin_wheel_kb(prizes: list[dict[str, object]]) -> Kb:
    rows: list[list[Btn]] = []
    for p in prizes:
        emoji = str(p.get("emoji") or "🎁")
        mark = "🟢" if int(p["active"]) else "⚫️"
        title = str(p["title"])
        if len(title) > 22:
            title = title[:21] + "…"
        pct = wheel.format_percent(float(p["chance"]))
        rows.append(
            [
                Btn(
                    text=f"{mark} #{p['id']} {emoji} {title} · {pct}",
                    callback_data=f"adm:wp:{p['id']}",
                )
            ]
        )
    rows.append([Btn(text="➕ Добавить приз", callback_data="adm:wadd")])
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_wheel_pick(products: list[Product], existing: set[int]) -> Kb:
    rows: list[list[Btn]] = []
    for p in products:
        mark = "♻️" if p.id in existing else "➕"
        stock = "♾" if p.unlimited else f"{p.stock} шт."
        title = p.title if len(p.title) <= 30 else p.title[:29] + "…"
        rows.append(
            [
                Btn(
                    text=f"{mark} #{p.id} {title} · {stock}",
                    callback_data=f"adm:wpick:{p.id}",
                )
            ]
        )
    rows.append([Btn(text="❌ Отменить", callback_data="adm:wheel")])
    return _grid(rows)


def admin_wheel_card(prize: dict[str, object]) -> Kb:
    pid = int(prize["id"])
    toggle = "🙈 Выключить" if int(prize["active"]) else "👁 Включить"
    return _grid(
        [
            [Btn(text="✏️ Изменить процент", callback_data=f"adm:wch:{pid}")],
            [Btn(text=toggle, callback_data=f"adm:wtog:{pid}")],
            [Btn(text="🗑 Удалить", callback_data=f"adm:wdel:{pid}")],
            [Btn(text="◀️ К барабану", callback_data="adm:wheel")],
        ]
    )


def wheel_delete_confirm(prize_id: int) -> Kb:
    return _grid(
        [
            [Btn(text="🗑 Да, убрать приз", callback_data=f"adm:wdel_yes:{prize_id}")],
            [Btn(text="◀️ Отмена", callback_data=f"adm:wp:{prize_id}")],
        ]
    )


# ---------------- токены ----------------
def wallet_kb(balance: int = 0) -> Kb:
    rows: list[list[Btn]] = []
    pair: list[Btn] = []
    for stars in currency.PACKS:
        tokens = currency.tokens_for_stars(stars)
        pair.append(
            Btn(
                text=f"{stars} ⭐ → {currency.format_tokens(tokens)}",
                callback_data=f"wal:buy:{stars}",
            )
        )
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([Btn(text="✏️ Своя сумма в звёздах", callback_data="wal:custom")])
    rows.append(
        [
            Btn(text="🔄 Обновить", callback_data="wal"),
            Btn(text="🏠 В меню", callback_data="menu"),
        ]
    )
    return _grid(rows)


def wallet_custom_kb() -> Kb:
    return _grid(
        [
            [Btn(text="◀️ К токенам", callback_data="wal")],
        ]
    )


def admin_tokens_kb(holders: list[tuple[int, str]]) -> Kb:
    rows = [
        [Btn(text=label, callback_data=f"adm:buyer:{uid}")]
        for uid, label in holders
    ]
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_grant_cancel(uid: int) -> Kb:
    return _grid(
        [
            [Btn(text="◀️ Отмена", callback_data=f"adm:buyer:{uid}")],
        ]
    )


# ---------------- конкурс ----------------
def contest_kb(entered: bool) -> Kb:
    rows: list[list[Btn]] = []
    if entered:
        rows.append([Btn(text="✅ Ты в розыгрыше", callback_data="noop")])
    else:
        rows.append([Btn(text="🎟 Участвовать · бесплатно", callback_data="contest:join")])
    rows.append(
        [
            Btn(text="🔄 Обновить", callback_data="contest"),
            Btn(text="🏠 В меню", callback_data="menu"),
        ]
    )
    return _grid(rows)


def contest_winner_kb() -> Kb:
    return _grid(
        [
            [
                Btn(text="🎉 К конкурсу", callback_data="contest"),
                Btn(text="🏠 В меню", callback_data="menu"),
            ]
        ]
    )


def admin_contest_kb(has_entries: bool) -> Kb:
    rows: list[list[Btn]] = []
    if has_entries:
        rows.append([Btn(text="🎲 Разыграть победителя", callback_data="adm:cdraw")])
    else:
        rows.append([Btn(text="⏳ Ждём участников", callback_data="noop")])
    rows.append(
        [
            Btn(text="✏️ Изменить приз", callback_data="adm:cprize"),
            Btn(text="🔄 Обновить", callback_data="adm:contest"),
        ]
    )
    rows.append([Btn(text="◀️ Назад", callback_data="adm")])
    return _grid(rows)


def admin_contest_confirm(round_no: int) -> Kb:
    return _grid(
        [
            [Btn(text="🎲 Да, разыграть", callback_data=f"adm:cdraw_yes:{int(round_no)}")],
            [Btn(text="▶️ Отмена", callback_data="adm:contest")],
        ]
    )


def admin_contest_result_kb() -> Kb:
    return _grid(
        [
            [
                Btn(text="🎉 К конкурсу", callback_data="adm:contest"),
                Btn(text="🛠 В панель", callback_data="adm"),
            ]
        ]
    )
