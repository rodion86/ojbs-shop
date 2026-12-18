"""Слой данных: SQLite через aiosqlite. Одно соединение на процесс."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

from bot.contest import DEFAULT_PRIZE_TOKENS
from bot.currency import TOKEN_RATE

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS categories (
    slug       TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    emoji      TEXT NOT NULL DEFAULT '📦',
    sort       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    category_slug TEXT NOT NULL REFERENCES categories(slug) ON DELETE CASCADE,
    title         TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    price_stars   INTEGER NOT NULL CHECK (price_stars > 0),
    price_tokens  INTEGER NOT NULL DEFAULT 0,    -- 0 = авто: price_stars * 2
    stock         INTEGER NOT NULL DEFAULT -1,   -- -1 = без ограничений
    delivery      TEXT NOT NULL DEFAULT '',      -- что получает покупатель
    photo_id      TEXT NOT NULL DEFAULT '',      -- telegram file_id картинки
    active        INTEGER NOT NULL DEFAULT 1,
    owner_id      INTEGER NOT NULL DEFAULT 0,     -- 0 = товар администрации
    review        INTEGER NOT NULL DEFAULT 0,     -- 1 = ждёт проверки админом
    sort          INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_products_cat ON products(category_slug, active, sort);

CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    username    TEXT,
    product_id  INTEGER NOT NULL,
    title       TEXT NOT NULL,
    amount      INTEGER NOT NULL,
    tokens      INTEGER NOT NULL DEFAULT 0,  -- сколько токенов начислено/списано
    payload     TEXT NOT NULL UNIQUE,
    status      TEXT NOT NULL DEFAULT 'pending',
    charge_id   TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    paid_at     TEXT
);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT,
    first_name    TEXT,
    is_admin      INTEGER NOT NULL DEFAULT 0,
    balance       INTEGER NOT NULL DEFAULT 0,  -- внутренние токены (1 ⭐ = 2 🪙)
    phone         TEXT,
    registered_at TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Персонал: админы, поддержка и продавцы. Личность может быть известна по id,
-- по нику или по обоим сразу — как получится в момент выдачи роли.
-- Продавец видит только свои товары, новые уходят админу на проверку.
CREATE TABLE IF NOT EXISTS staff (
    user_id  INTEGER,
    username TEXT,
    role     TEXT NOT NULL CHECK (role IN ('admin', 'support', 'seller')),
    added_by INTEGER,
    added_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id),
    UNIQUE (username)
);

CREATE TABLE IF NOT EXISTS tickets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    status     TEXT NOT NULL DEFAULT 'open',  -- open | taken | escalated | closed
    taken_by   INTEGER,
    unread     INTEGER NOT NULL DEFAULT 0,    -- сообщения покупателя, ещё не прочитанные
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    closed_at  TEXT
);

CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id, status);

CREATE TABLE IF NOT EXISTS ticket_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id   INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    author_id   INTEGER NOT NULL,
    author_role TEXT NOT NULL CHECK (author_role IN ('buyer', 'support', 'admin')),
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_tm_ticket ON ticket_messages(ticket_id, id);

-- Ежедневный барабан: приз = товар из магазина + шанс в процентах.
-- Один товар может стоять в барабане только одним призом.
CREATE TABLE IF NOT EXISTS wheel_prizes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    chance     REAL NOT NULL DEFAULT 10,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_wheel_prizes_product ON wheel_prizes(product_id);

CREATE TABLE IF NOT EXISTS wheel_spins (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    prize_id   INTEGER,
    product_id INTEGER NOT NULL,
    title      TEXT NOT NULL,
    chance     REAL NOT NULL DEFAULT 0,
    spun_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_wheel_spins_user ON wheel_spins(user_id, id DESC);

-- Покупка токенов за звёзды Telegram (отдельно от заказов товаров).
CREATE TABLE IF NOT EXISTS token_orders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    tokens     INTEGER NOT NULL,
    stars      INTEGER NOT NULL,
    payload    TEXT NOT NULL UNIQUE,
    status     TEXT NOT NULL DEFAULT 'pending',
    charge_id  TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    paid_at    TEXT
);

CREATE INDEX IF NOT EXISTS idx_token_orders_user ON token_orders(user_id, id DESC);

-- Журнал движения токенов: пополнения, выдача админом, покупки, возвраты, призы.
CREATE TABLE IF NOT EXISTS token_ledger (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    delta      INTEGER NOT NULL,
    kind       TEXT NOT NULL,          -- topup | admin | purchase | refund | contest
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_token_ledger_user ON token_ledger(user_id, id DESC);

-- Конкурс с случайным победителем: один бесплатный билет на человека за раунд.
-- Настройки раунда и приза — key/value, чтобы переживать рестарты и синхронизацию.
CREATE TABLE IF NOT EXISTS contest_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT OR IGNORE INTO contest_settings (key, value) VALUES ('contest_round', '1');
INSERT OR IGNORE INTO contest_settings (key, value) VALUES ('contest_prize', '1000');

CREATE TABLE IF NOT EXISTS contest_entries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    round      INTEGER NOT NULL DEFAULT 1,
    user_id    INTEGER NOT NULL,
    entered_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (round, user_id)
);

CREATE INDEX IF NOT EXISTS idx_contest_entries_round ON contest_entries(round, id);

CREATE TABLE IF NOT EXISTS contest_winners (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    round        INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    username     TEXT,
    first_name   TEXT,
    prize_tokens INTEGER NOT NULL,
    drawn_by     INTEGER,
    drawn_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_contest_winners_round ON contest_winners(round DESC, id DESC);
"""

SEED: tuple[tuple[str, str, str, int], ...] = (
    ("pubg", "PUBG Mobile", "🎯", 10),
    ("mc-license", "Minecraft Лицензия", "🟩", 20),
    ("mc-funtime", "Minecraft FunTime", "🟨", 30),
    ("mc-reallyworld", "Minecraft ReallyWorld", "🟦", 40),
    ("fortnite", "Fortnite", "🛸", 50),
)

DEMO: tuple[tuple[str, str, str, int, int, str], ...] = (
    (
        "pubg", "PUBG Mobile • аккаунт с Conqueror",
        "Сезонный Conqueror, скины на M416 и AKM, привязка чистая.",
        450, 3, "ЛОГИН: example@mail.com\nПАРОЛЬ: ChangeMe123\nПочта в комплекте.",
    ),
    (
        "mc-license", "Minecraft Java • лицензия",
        "Полный доступ, смена почты и ника поддерживается.",
        250, 5, "Аккаунт Minecraft: login / password.\nИнструкция по смене почты внутри.",
    ),
    (
        "mc-funtime", "FunTime • донат-кейс",
        "Набор на сервере FunTime, выдача через администратора сервера.",
        180, -1, "Промокод: FT-XXXX-XXXX\nАктивация: /promo на сервере FunTime.",
    ),
    (
        "mc-reallyworld", "ReallyWorld • привилегия",
        "Привилегия на ReallyWorld, срок 30 дней.",
        220, -1, "Промокод: RW-XXXX-XXXX\nАктивация: /code на сервере ReallyWorld.",
    ),
    (
        "fortnite", "Fortnite • аккаунт с OG-скинами",
        "Редкие скины, полный доступ к почте, регион EU.",
        890, 2, "ЛОГИН: example@mail.com\nПАРОЛЬ: ChangeMe123",
    ),
)


@dataclass(slots=True)
class Category:
    slug: str
    title: str
    emoji: str


@dataclass(slots=True)
class Product:
    id: int
    category_slug: str
    title: str
    description: str
    price_stars: int
    stock: int
    delivery: str
    photo_id: str
    active: int
    owner_id: int = 0
    review: int = 0
    price_tokens: int = 0

    @property
    def unlimited(self) -> bool:
        return self.stock < 0

    @property
    def token_price(self) -> int:
        """Цена в токенах. 0 в базе = авто по курсу price_stars * 2."""
        if self.price_tokens > 0:
            return self.price_tokens
        return self.price_stars * TOKEN_RATE

    @property
    def in_stock(self) -> bool:
        return self.unlimited or self.stock > 0

    @property
    def stock_label(self) -> str:
        if self.unlimited:
            return "∞"
        if self.stock <= 0:
            return "нет в наличии"
        return f"{self.stock} шт."


def _row_to_product(row: aiosqlite.Row) -> Product:
    return Product(
        id=row["id"],
        category_slug=row["category_slug"],
        title=row["title"],
        description=row["description"],
        price_stars=row["price_stars"],
        stock=row["stock"],
        delivery=row["delivery"],
        photo_id=row["photo_id"],
        active=row["active"],
        owner_id=row["owner_id"] if "owner_id" in row.keys() else 0,
        review=row["review"] if "review" in row.keys() else 0,
        price_tokens=row["price_tokens"] if "price_tokens" in row.keys() else 0,
    )


class Repo:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._db: aiosqlite.Connection | None = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Repo.connect() не вызван")
        return self._db

    async def connect(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(SCHEMA)
        await self._db.commit()
        await self._migrate()
        await self._seed()

    async def _migrate(self) -> None:
        """Догоняет схему на базах, созданных прошлыми версиями."""
        cur = await self.db.execute("PRAGMA table_info(products)")
        cols = {row["name"] for row in await cur.fetchall()}
        if "photo_id" not in cols:
            await self.db.execute(
                "ALTER TABLE products ADD COLUMN photo_id TEXT NOT NULL DEFAULT ''"
            )
        if "owner_id" not in cols:
            await self.db.execute(
                "ALTER TABLE products ADD COLUMN owner_id INTEGER NOT NULL DEFAULT 0"
            )
        if "review" not in cols:
            await self.db.execute(
                "ALTER TABLE products ADD COLUMN review INTEGER NOT NULL DEFAULT 0"
            )
        if "price_tokens" not in cols:
            await self.db.execute(
                "ALTER TABLE products ADD COLUMN price_tokens INTEGER NOT NULL DEFAULT 0"
            )
        await self.db.commit()

        # Старая таблица персонала знала только admin/support — CHECK не даёт
        # вписать продавца. Пересобираем таблицу, данные переносим как есть.
        cur = await self.db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'staff'"
        )
        row = await cur.fetchone()
        ddl = str(row["sql"]) if row and row["sql"] else ""
        if ddl and "seller" not in ddl:
            await self.db.executescript(
                """
                BEGIN;
                ALTER TABLE staff RENAME TO staff_old;
                CREATE TABLE staff (
                    user_id  INTEGER,
                    username TEXT,
                    role     TEXT NOT NULL CHECK (role IN ('admin', 'support', 'seller')),
                    added_by INTEGER,
                    added_at TEXT NOT NULL DEFAULT (datetime('now')),
                    UNIQUE (user_id),
                    UNIQUE (username)
                );
                INSERT OR IGNORE INTO staff (user_id, username, role, added_by, added_at)
                    SELECT user_id, username, role, added_by, added_at FROM staff_old;
                DROP TABLE staff_old;
                COMMIT;
                """
            )

        cur = await self.db.execute("PRAGMA table_info(users)")
        ucols = {row["name"] for row in await cur.fetchall()}
        if "phone" not in ucols:
            await self.db.execute("ALTER TABLE users ADD COLUMN phone TEXT")
        if "registered_at" not in ucols:
            await self.db.execute("ALTER TABLE users ADD COLUMN registered_at TEXT")
        if "balance" not in ucols:
            await self.db.execute(
                "ALTER TABLE users ADD COLUMN balance INTEGER NOT NULL DEFAULT 0"
            )
        await self.db.commit()

        cur = await self.db.execute("PRAGMA table_info(orders)")
        ocols = {row["name"] for row in await cur.fetchall()}
        if "tokens" not in ocols:
            await self.db.execute(
                "ALTER TABLE orders ADD COLUMN tokens INTEGER NOT NULL DEFAULT 0"
            )
        await self.db.commit()

        cur = await self.db.execute("PRAGMA table_info(tickets)")
        tcols = {row["name"] for row in await cur.fetchall()}
        if "unread" not in tcols:
            await self.db.execute(
                "ALTER TABLE tickets ADD COLUMN unread INTEGER NOT NULL DEFAULT 0"
            )
            await self.db.commit()

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    async def _seed(self) -> None:
        cur = await self.db.execute("SELECT COUNT(*) AS n FROM categories")
        row = await cur.fetchone()
        if row and row["n"]:
            return
        await self.db.executemany(
            "INSERT INTO categories (slug, title, emoji, sort) VALUES (?, ?, ?, ?)",
            SEED,
        )
        await self.db.executemany(
            "INSERT INTO products (category_slug, title, description, price_stars, stock, delivery) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            DEMO,
        )
        await self.db.commit()

    # ---------------- categories ----------------
    async def categories(self) -> list[Category]:
        cur = await self.db.execute(
            "SELECT c.slug, c.title, c.emoji FROM categories c "
            "ORDER BY c.sort, c.title"
        )
        return [Category(r["slug"], r["title"], r["emoji"]) for r in await cur.fetchall()]

    async def category(self, slug: str) -> Category | None:
        cur = await self.db.execute(
            "SELECT slug, title, emoji FROM categories WHERE slug = ?", (slug,)
        )
        row = await cur.fetchone()
        return Category(row["slug"], row["title"], row["emoji"]) if row else None

    async def add_category(self, slug: str, title: str, emoji: str = "📦") -> None:
        await self.db.execute(
            "INSERT OR IGNORE INTO categories (slug, title, emoji) VALUES (?, ?, ?)",
            (slug, title, emoji),
        )
        await self.db.commit()

    # ---------------- products ----------------
    async def products(self, category_slug: str | None = None, *, active_only: bool = True) -> list[Product]:
        sql = "SELECT * FROM products WHERE 1=1"
        args: list[object] = []
        if category_slug is not None:
            sql += " AND category_slug = ?"
            args.append(category_slug)
        if active_only:
            # Витрина: только одобренные позиции. Товары продавцов на проверке
            # покупателю не видны.
            sql += " AND active = 1 AND review = 0"
        sql += " ORDER BY sort, id"
        cur = await self.db.execute(sql, args)
        return [_row_to_product(r) for r in await cur.fetchall()]

    async def products_of(self, owner_id: int) -> list[Product]:
        """Витрина продавца: только его товары, в любом статусе проверки."""
        cur = await self.db.execute(
            "SELECT * FROM products WHERE owner_id = ? ORDER BY id DESC", (owner_id,)
        )
        return [_row_to_product(r) for r in await cur.fetchall()]

    async def products_pending(self) -> list[Product]:
        cur = await self.db.execute(
            "SELECT * FROM products WHERE review = 1 ORDER BY id"
        )
        return [_row_to_product(r) for r in await cur.fetchall()]

    async def pending_count(self) -> int:
        cur = await self.db.execute("SELECT COUNT(*) AS n FROM products WHERE review = 1")
        row = await cur.fetchone()
        return int(row["n"]) if row else 0

    async def set_review(self, product_id: int, review: int) -> None:
        await self.db.execute(
            "UPDATE products SET review = ? WHERE id = ?", (review, product_id)
        )
        await self.db.commit()

    async def set_active(self, product_id: int, active: int) -> None:
        await self.db.execute(
            "UPDATE products SET active = ? WHERE id = ?", (active, product_id)
        )
        await self.db.commit()

    async def user_card(self, user_id: int) -> dict[str, object] | None:
        cur = await self.db.execute(
            "SELECT id, username, first_name, balance FROM users WHERE id = ?",
            (user_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def find_user(self, key: str) -> dict[str, object] | None:
        """Ищет пользователя по числовому id или нику (без @)."""
        raw = key.strip()
        if not raw:
            return None
        if raw.isdigit():
            cur = await self.db.execute(
                "SELECT id, username, first_name, balance FROM users WHERE id = ?",
                (int(raw),),
            )
        else:
            cur = await self.db.execute(
                "SELECT id, username, first_name, balance FROM users "
                "WHERE lower(username) = ?",
                (raw.lstrip("@").lower(),),
            )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def owner_of(self, product_id: int) -> int:
        cur = await self.db.execute(
            "SELECT owner_id FROM products WHERE id = ?", (product_id,)
        )
        row = await cur.fetchone()
        return int(row["owner_id"]) if row else 0

    async def product(self, product_id: int) -> Product | None:
        cur = await self.db.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = await cur.fetchone()
        return _row_to_product(row) if row else None

    async def counts_by_category(self) -> dict[str, int]:
        cur = await self.db.execute(
            "SELECT category_slug, COUNT(*) AS n FROM products "
            "WHERE active = 1 AND review = 0 "
            "GROUP BY category_slug"
        )
        return {r["category_slug"]: r["n"] for r in await cur.fetchall()}

    async def add_product(
        self,
        category_slug: str,
        title: str,
        description: str,
        price_stars: int,
        stock: int,
        delivery: str,
        photo_id: str = "",
        owner_id: int = 0,
        review: int = 0,
    ) -> int:
        cur = await self.db.execute(
            "INSERT INTO products "
            "(category_slug, title, description, price_stars, stock, delivery, photo_id, "
            "owner_id, review) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                category_slug,
                title,
                description,
                price_stars,
                stock,
                delivery,
                photo_id,
                owner_id,
                review,
            ),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def set_price(self, product_id: int, price_stars: int) -> None:
        await self.db.execute(
            "UPDATE products SET price_stars = ? WHERE id = ?", (price_stars, product_id)
        )
        await self.db.commit()

    async def set_token_price(self, product_id: int, price_tokens: int) -> None:
        """0 — авто по курсу (звёзды * 2)."""
        await self.db.execute(
            "UPDATE products SET price_tokens = ? WHERE id = ?",
            (max(0, price_tokens), product_id),
        )
        await self.db.commit()

    async def set_stock(self, product_id: int, stock: int) -> None:
        await self.db.execute("UPDATE products SET stock = ? WHERE id = ?", (stock, product_id))
        await self.db.commit()

    async def set_delivery(self, product_id: int, delivery: str) -> None:
        await self.db.execute(
            "UPDATE products SET delivery = ? WHERE id = ?", (delivery, product_id)
        )
        await self.db.commit()

    async def set_photo(self, product_id: int, photo_id: str) -> None:
        await self.db.execute(
            "UPDATE products SET photo_id = ? WHERE id = ?", (photo_id, product_id)
        )
        await self.db.commit()

    async def toggle_product(self, product_id: int) -> int:
        await self.db.execute(
            "UPDATE products SET active = 1 - active WHERE id = ?", (product_id,)
        )
        await self.db.commit()
        cur = await self.db.execute("SELECT active FROM products WHERE id = ?", (product_id,))
        row = await cur.fetchone()
        return int(row["active"]) if row else 0

    async def delete_product(self, product_id: int) -> None:
        await self.db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        # Приз барабана без товара не нужен — чистим за ним.
        await self.db.execute("DELETE FROM wheel_prizes WHERE product_id = ?", (product_id,))
        await self.db.commit()

    async def take_one(self, product_id: int) -> bool:
        """Атомарно списывает единицу товара. False - раскупили."""
        cur = await self.db.execute(
            "UPDATE products SET stock = stock - 1 WHERE id = ? AND stock > 0",
            (product_id,),
        )
        await self.db.commit()
        return cur.rowcount > 0

    # ---------------- orders ----------------
    async def create_order(
        self, user_id: int, username: str | None, product: Product, payload: str
    ) -> int:
        cur = await self.db.execute(
            "INSERT INTO orders (user_id, username, product_id, title, amount, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, product.id, product.title, product.price_stars, payload),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def order_by_payload(self, payload: str) -> dict[str, object] | None:
        cur = await self.db.execute("SELECT * FROM orders WHERE payload = ?", (payload,))
        row = await cur.fetchone()
        return dict(row) if row else None

    async def mark_paid(self, order_id: int, charge_id: str) -> bool:
        cur = await self.db.execute(
            "UPDATE orders SET status = 'paid', charge_id = ?, paid_at = datetime('now') "
            "WHERE id = ? AND status = 'pending'",
            (charge_id, order_id),
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def mark_failed(self, order_id: int, reason: str) -> None:
        await self.db.execute(
            "UPDATE orders SET status = ? WHERE id = ?", (f"failed:{reason}", order_id)
        )
        await self.db.commit()

    async def orders_of(self, user_id: int, limit: int = 10) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def orders_recent(self, limit: int = 20) -> list[dict[str, object]]:
        """Заказы вместе с данными покупателя — для админского раздела."""
        cur = await self.db.execute(
            "SELECT o.*, u.username AS buyer_username, u.first_name AS buyer_name "
            "FROM orders o LEFT JOIN users u ON u.id = o.user_id "
            "ORDER BY o.id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def order_full(self, order_id: int) -> dict[str, object] | None:
        cur = await self.db.execute(
            "SELECT o.*, u.username AS buyer_username, u.first_name AS buyer_name, "
            "p.description AS product_description, p.photo_id AS product_photo "
            "FROM orders o "
            "LEFT JOIN users u ON u.id = o.user_id "
            "LEFT JOIN products p ON p.id = o.product_id "
            "WHERE o.id = ?",
            (order_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def buyers(self, limit: int = 20) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT u.id, u.username, u.first_name, u.last_seen, u.balance, "
            "COUNT(o.id) AS orders_count, "
            "COALESCE(SUM(CASE WHEN o.status = 'paid' THEN o.amount ELSE 0 END), 0) AS spent "
            "FROM users u LEFT JOIN orders o ON o.user_id = u.id "
            "GROUP BY u.id ORDER BY orders_count DESC, u.last_seen DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    # ---------------- users / stats ----------------
    async def touch_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        await self.db.execute(
            "INSERT INTO users (id, username, first_name) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "username = excluded.username, first_name = excluded.first_name, "
            "last_seen = datetime('now')",
            (user_id, username, first_name),
        )
        await self.db.commit()

    async def ping(self, user_id: int, username: str | None, first_name: str | None) -> None:
        """Отметка активности. Создаёт запись, если человек раньше не писал."""
        await self.db.execute(
            "INSERT INTO users (id, username, first_name) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "username = COALESCE(excluded.username, users.username), "
            "first_name = COALESCE(excluded.first_name, users.first_name), "
            "last_seen = datetime('now')",
            (user_id, username, first_name),
        )
        await self.db.commit()

    async def online(self, minutes: int = 5, limit: int = 30) -> list[dict[str, object]]:
        """Кто действовал в боте за последние N минут."""
        cur = await self.db.execute(
            "SELECT id, username, first_name, last_seen, "
            "CAST((julianday('now') - julianday(last_seen)) * 1440 AS INTEGER) AS minutes_ago "
            "FROM users WHERE last_seen >= datetime('now', ?) "
            "ORDER BY last_seen DESC LIMIT ?",
            (f"-{minutes} minutes", limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def activity_stats(self) -> dict[str, int]:
        async def scalar(minutes: int) -> int:
            cur = await self.db.execute(
                "SELECT COUNT(*) FROM users WHERE last_seen >= datetime('now', ?)",
                (f"-{minutes} minutes",),
            )
            row = await cur.fetchone()
            return int(row[0]) if row else 0

        return {
            "online_5": await scalar(5),
            "online_60": await scalar(60),
            "online_1440": await scalar(1440),
        }

    async def stats(self) -> dict[str, int]:
        async def scalar(sql: str, args: tuple[object, ...] = ()) -> int:
            cur = await self.db.execute(sql, args)
            row = await cur.fetchone()
            return int(row[0]) if row and row[0] is not None else 0

        return {
            "users": await scalar("SELECT COUNT(*) FROM users"),
            "orders": await scalar("SELECT COUNT(*) FROM orders"),
            "paid": await scalar("SELECT COUNT(*) FROM orders WHERE status = 'paid'"),
            "stars": await scalar("SELECT COALESCE(SUM(amount),0) FROM orders WHERE status = 'paid'"),
            "products": await scalar("SELECT COUNT(*) FROM products"),
            "hidden": await scalar("SELECT COUNT(*) FROM products WHERE active = 0"),
            "online_5": await scalar(
                "SELECT COUNT(*) FROM users WHERE last_seen >= datetime('now', '-5 minutes')"
            ),
            "online_60": await scalar(
                "SELECT COUNT(*) FROM users WHERE last_seen >= datetime('now', '-60 minutes')"
            ),
            "tickets_open": await scalar(
                "SELECT COUNT(*) FROM tickets WHERE status IN ('open', 'taken', 'escalated')"
            ),
            "registered": await scalar(
                "SELECT COUNT(*) FROM users WHERE phone IS NOT NULL AND phone <> ''"
            ),
            "review": await scalar("SELECT COUNT(*) FROM products WHERE review = 1"),
            "tokens": await scalar("SELECT COALESCE(SUM(balance), 0) FROM users"),
        }

    async def export_rows(self) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT p.id, p.category_slug, p.title, p.description, p.price_stars, "
            "p.stock, p.active, c.title AS category_title, c.emoji "
            "FROM products p JOIN categories c ON c.slug = p.category_slug "
            "WHERE p.active = 1 AND p.review = 0 ORDER BY c.sort, p.sort, p.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    # ---------------- роли ----------------
    async def role_of(self, user_id: int, username: str | None) -> str | None:
        """Роль человека: admin, support или None. Ищет по id, потом по нику."""
        uname = (username or "").lower().lstrip("@")
        if uname:
            sql = (
                "SELECT role FROM staff WHERE user_id = ? OR username = ? "
                "ORDER BY (user_id IS NOT NULL) DESC LIMIT 1"
            )
            args: tuple[object, ...] = (user_id, uname)
        else:
            sql = "SELECT role FROM staff WHERE user_id = ? LIMIT 1"
            args = (user_id,)
        cur = await self.db.execute(sql, args)
        row = await cur.fetchone()
        return str(row["role"]) if row else None

    async def set_role(
        self,
        *,
        user_id: int | None,
        username: str | None,
        role: str,
        added_by: int | None,
    ) -> None:
        """Выдаёт роль. Прошлая запись того же человека снимается, чтобы не ловить UNIQUE."""
        if role not in {"admin", "support", "seller"}:
            raise ValueError(f"неизвестная роль: {role}")
        if user_id is None and not username:
            raise ValueError("нужен user_id или username")
        uname = (username or "").lower().lstrip("@") or None
        if user_id is not None:
            await self.db.execute("DELETE FROM staff WHERE user_id = ?", (user_id,))
        if uname:
            await self.db.execute("DELETE FROM staff WHERE username = ?", (uname,))
        await self.db.execute(
            "INSERT INTO staff (user_id, username, role, added_by) VALUES (?, ?, ?, ?)",
            (user_id, uname, role, added_by),
        )
        await self.db.commit()

    async def remove_role(self, key: str) -> bool:
        """Снимает роль. key: 'u:<id>' или 'n:<ник>'."""
        kind, _, value = key.partition(":")
        if kind == "u":
            cur = await self.db.execute("DELETE FROM staff WHERE user_id = ?", (value,))
        elif kind == "n":
            cur = await self.db.execute(
                "DELETE FROM staff WHERE username = ?", (value.lower(),)
            )
        else:
            return False
        await self.db.commit()
        removed = cur.rowcount > 0
        return removed

    async def staff_list(self) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT s.user_id, s.username, s.role, s.added_at, u.first_name "
            "FROM staff s LEFT JOIN users u ON u.id = s.user_id "
            "ORDER BY s.role, s.added_at"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def staff_ids(self, roles: tuple[str, ...] = ("admin", "support")) -> list[int]:
        marks = ",".join("?" * len(roles))
        cur = await self.db.execute(
            f"SELECT user_id FROM staff WHERE role IN ({marks}) AND user_id IS NOT NULL",
            roles,
        )
        return [int(r["user_id"]) for r in await cur.fetchall()]

    # ---------------- обращения ----------------
    async def active_ticket(self, user_id: int) -> dict[str, object] | None:
        cur = await self.db.execute(
            "SELECT * FROM tickets WHERE user_id = ? "
            "AND status IN ('open', 'taken', 'escalated') ORDER BY id DESC LIMIT 1",
            (user_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def create_ticket(self, user_id: int) -> int:
        cur = await self.db.execute(
            "INSERT INTO tickets (user_id) VALUES (?)", (user_id,)
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def add_ticket_message(
        self, ticket_id: int, author_id: int, author_role: str, text: str
    ) -> int:
        cur = await self.db.execute(
            "INSERT INTO ticket_messages (ticket_id, author_id, author_role, text) "
            "VALUES (?, ?, ?, ?)",
            (ticket_id, author_id, author_role, text[:3500]),
        )
        # Сообщение покупателя — счётчик непрочитанного для персонала.
        bump = ", unread = unread + 1" if author_role == "buyer" else ""
        await self.db.execute(
            "UPDATE tickets SET updated_at = datetime('now')" + bump + " WHERE id = ?",
            (ticket_id,),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def clear_unread(self, ticket_id: int) -> None:
        await self.db.execute(
            "UPDATE tickets SET unread = 0 WHERE id = ?", (ticket_id,)
        )
        await self.db.commit()

    async def ticket(self, ticket_id: int) -> dict[str, object] | None:
        cur = await self.db.execute(
            "SELECT t.*, u.username AS buyer_username, u.first_name AS buyer_name, "
            "u.last_seen AS buyer_last_seen "
            "FROM tickets t LEFT JOIN users u ON u.id = t.user_id WHERE t.id = ?",
            (ticket_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def ticket_messages(
        self, ticket_id: int, limit: int = 30
    ) -> list[dict[str, object]]:
        """Последние N сообщений в хронологическом порядке."""
        cur = await self.db.execute(
            "SELECT * FROM (SELECT * FROM ticket_messages WHERE ticket_id = ? "
            "ORDER BY id DESC LIMIT ?) ORDER BY id",
            (ticket_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def tickets(
        self, statuses: tuple[str, ...] | None = None, limit: int = 20
    ) -> list[dict[str, object]]:
        sql = (
            "SELECT t.*, u.username AS buyer_username, u.first_name AS buyer_name, "
            "(SELECT COUNT(*) FROM ticket_messages m WHERE m.ticket_id = t.id) AS messages "
            "FROM tickets t LEFT JOIN users u ON u.id = t.user_id"
        )
        args: list[object] = []
        if statuses:
            marks = ",".join("?" * len(statuses))
            sql += f" WHERE t.status IN ({marks})"
            args.extend(statuses)
        sql += " ORDER BY t.updated_at DESC LIMIT ?"
        args.append(limit)
        cur = await self.db.execute(sql, args)
        return [dict(r) for r in await cur.fetchall()]

    async def take_ticket(self, ticket_id: int, staff_id: int) -> bool:
        cur = await self.db.execute(
            "UPDATE tickets SET status = 'taken', taken_by = ?, updated_at = datetime('now') "
            "WHERE id = ? AND status = 'open'",
            (staff_id, ticket_id),
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def escalate_ticket(self, ticket_id: int) -> bool:
        cur = await self.db.execute(
            "UPDATE tickets SET status = 'escalated', updated_at = datetime('now') "
            "WHERE id = ? AND status IN ('open', 'taken')",
            (ticket_id,),
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def close_ticket(self, ticket_id: int) -> bool:
        cur = await self.db.execute(
            "UPDATE tickets SET status = 'closed', closed_at = datetime('now'), "
            "updated_at = datetime('now') WHERE id = ? AND status <> 'closed'",
            (ticket_id,),
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def ticket_stats(self) -> dict[str, int]:
        cur = await self.db.execute(
            "SELECT status, COUNT(*) AS n FROM tickets GROUP BY status"
        )
        got = {str(r["status"]): int(r["n"]) for r in await cur.fetchall()}
        cur = await self.db.execute(
            "SELECT COALESCE(SUM(unread), 0) AS n FROM tickets "
            "WHERE status IN ('open', 'taken', 'escalated')"
        )
        row = await cur.fetchone()
        unread = int(row["n"]) if row else 0
        return {
            "open": got.get("open", 0),
            "taken": got.get("taken", 0),
            "escalated": got.get("escalated", 0),
            "closed": got.get("closed", 0),
            "unread": unread,
        }

    # ---------------- регистрация по номеру ----------------
    async def set_phone(
        self, user_id: int, phone: str, username: str | None, first_name: str | None
    ) -> None:
        await self.db.execute(
            "INSERT INTO users (id, username, first_name, phone, registered_at) "
            "VALUES (?, ?, ?, ?, datetime('now')) "
            "ON CONFLICT(id) DO UPDATE SET "
            "phone = excluded.phone, "
            "registered_at = COALESCE(users.registered_at, datetime('now')), "
            "username = COALESCE(excluded.username, users.username), "
            "first_name = COALESCE(excluded.first_name, users.first_name), "
            "last_seen = datetime('now')",
            (user_id, username, first_name, phone),
        )
        await self.db.commit()

    async def phone_of(self, user_id: int) -> str | None:
        cur = await self.db.execute("SELECT phone FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        value = row["phone"] if row else None
        return str(value) if value else None

    async def registered(self, limit: int = 30) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT id, username, first_name, phone, registered_at, last_seen, "
            "(SELECT COUNT(*) FROM orders o WHERE o.user_id = users.id) AS orders "
            "FROM users WHERE phone IS NOT NULL AND phone <> '' "
            "ORDER BY registered_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def registered_count(self) -> int:
        cur = await self.db.execute(
            "SELECT COUNT(*) FROM users WHERE phone IS NOT NULL AND phone <> ''"
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    # ---------------- токены ----------------
    async def balance_of(self, user_id: int) -> int:
        cur = await self.db.execute(
            "SELECT balance FROM users WHERE id = ?", (user_id,)
        )
        row = await cur.fetchone()
        return int(row["balance"]) if row and row["balance"] else 0

    async def add_tokens(
        self, user_id: int, delta: int, kind: str, note: str = ""
    ) -> int:
        """Меняет баланс на delta (плюс/минус) и пишет в журнал.

        Для списания по инициативе админа допустим минус; баланс ниже нуля
        не уходит — вызывающий код проверяет shortfall заранее.
        """
        await self.db.execute(
            "INSERT INTO users (id, balance) VALUES (?, ?) "
            "ON CONFLICT(id) DO UPDATE SET balance = MAX(0, users.balance + ?)",
            (user_id, max(0, delta), delta),
        )
        await self.db.execute(
            "INSERT INTO token_ledger (user_id, delta, kind, note) VALUES (?, ?, ?, ?)",
            (user_id, delta, kind, note[:200]),
        )
        await self.db.commit()
        return await self.balance_of(user_id)

    async def spend_tokens(self, user_id: int, amount: int, note: str = "") -> bool:
        """Атомарно списывает токены. False — не хватило баланса."""
        if amount <= 0:
            return False
        cur = await self.db.execute(
            "UPDATE users SET balance = balance - ? WHERE id = ? AND balance >= ?",
            (amount, user_id, amount),
        )
        if cur.rowcount <= 0:
            await self.db.commit()
            return False
        await self.db.execute(
            "INSERT INTO token_ledger (user_id, delta, kind, note) VALUES (?, ?, 'purchase', ?)",
            (user_id, -amount, note[:200]),
        )
        await self.db.commit()
        return True

    async def token_ledger(self, user_id: int, limit: int = 10) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT * FROM token_ledger WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def create_token_order(
        self, user_id: int, tokens: int, stars: int, payload: str
    ) -> int:
        cur = await self.db.execute(
            "INSERT INTO token_orders (user_id, tokens, stars, payload) VALUES (?, ?, ?, ?)",
            (user_id, tokens, stars, payload),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def token_order_by_payload(self, payload: str) -> dict[str, object] | None:
        cur = await self.db.execute(
            "SELECT * FROM token_orders WHERE payload = ?", (payload,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def mark_token_order_paid(self, order_id: int, charge_id: str) -> bool:
        cur = await self.db.execute(
            "UPDATE token_orders SET status = 'paid', charge_id = ?, paid_at = datetime('now') "
            "WHERE id = ? AND status = 'pending'",
            (charge_id, order_id),
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def token_topups(self, user_id: int, limit: int = 10) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT * FROM token_orders WHERE user_id = ? AND status = 'paid' "
            "ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def log_token_purchase(
        self,
        user_id: int,
        username: str | None,
        product: Product,
        tokens: int,
        payload: str,
    ) -> int:
        """Покупка товара за токены: в истории заказ на 0 ⭐ с пометкой токенов."""
        cur = await self.db.execute(
            "INSERT INTO orders "
            "(user_id, username, product_id, title, amount, tokens, payload, status, charge_id, paid_at) "
            "VALUES (?, ?, ?, ?, 0, ?, ?, 'paid', 'tokens', datetime('now'))",
            (user_id, username, product.id, product.title, tokens, payload),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def token_holders(self, limit: int = 20) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT id, username, first_name, balance FROM users "
            "WHERE balance <> 0 ORDER BY balance DESC, id LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def token_stats(self) -> dict[str, int]:
        async def scalar(sql: str, args: tuple[object, ...] = ()) -> int:
            cur = await self.db.execute(sql, args)
            row = await cur.fetchone()
            return int(row[0]) if row and row[0] is not None else 0

        return {
            "balance": await scalar("SELECT COALESCE(SUM(balance), 0) FROM users"),
            "holders": await scalar("SELECT COUNT(*) FROM users WHERE balance > 0"),
            "topup": await scalar(
                "SELECT COALESCE(SUM(tokens), 0) FROM token_orders WHERE status = 'paid'"
            ),
            "stars": await scalar(
                "SELECT COALESCE(SUM(stars), 0) FROM token_orders WHERE status = 'paid'"
            ),
            "admin": await scalar(
                "SELECT COALESCE(SUM(delta), 0) FROM token_ledger WHERE kind = 'admin'"
            ),
            "spent": await scalar(
                "SELECT COALESCE(-SUM(delta), 0) FROM token_ledger WHERE kind = 'purchase'"
            ),
        }

    # ---------------- барабан ----------------
    _WHEEL_SELECT = (
        "SELECT w.id, w.product_id, w.chance, w.active, w.created_at, "
        "p.title, p.price_stars, p.stock, p.active AS product_active, p.review, "
        "c.emoji "
        "FROM wheel_prizes w "
        "JOIN products p ON p.id = w.product_id "
        "JOIN categories c ON c.slug = p.category_slug "
    )

    async def wheel_prizes(self) -> list[dict[str, object]]:
        cur = await self.db.execute(self._WHEEL_SELECT + "ORDER BY w.id")
        return [dict(r) for r in await cur.fetchall()]

    async def wheel_prize(self, prize_id: int) -> dict[str, object] | None:
        cur = await self.db.execute(
            self._WHEEL_SELECT + "WHERE w.id = ?", (prize_id,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def wheel_prize_for_product(self, product_id: int) -> dict[str, object] | None:
        cur = await self.db.execute(
            self._WHEEL_SELECT + "WHERE w.product_id = ?", (product_id,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def add_wheel_prize(self, product_id: int, chance: float) -> int:
        """Один приз на товар: повторная привязка просто обновляет процент."""
        cur = await self.db.execute(
            "SELECT id FROM wheel_prizes WHERE product_id = ?", (product_id,)
        )
        row = await cur.fetchone()
        if row:
            prize_id = int(row["id"])
            await self.db.execute(
                "UPDATE wheel_prizes SET chance = ?, active = 1 WHERE id = ?",
                (chance, prize_id),
            )
            await self.db.commit()
            return prize_id
        cur = await self.db.execute(
            "INSERT INTO wheel_prizes (product_id, chance) VALUES (?, ?)",
            (product_id, chance),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def set_wheel_chance(self, prize_id: int, chance: float) -> None:
        await self.db.execute(
            "UPDATE wheel_prizes SET chance = ? WHERE id = ?", (chance, prize_id)
        )
        await self.db.commit()

    async def toggle_wheel_prize(self, prize_id: int) -> int:
        await self.db.execute(
            "UPDATE wheel_prizes SET active = 1 - active WHERE id = ?", (prize_id,)
        )
        await self.db.commit()
        cur = await self.db.execute(
            "SELECT active FROM wheel_prizes WHERE id = ?", (prize_id,)
        )
        row = await cur.fetchone()
        return int(row["active"]) if row else 0

    async def delete_wheel_prize(self, prize_id: int) -> None:
        await self.db.execute("DELETE FROM wheel_prizes WHERE id = ?", (prize_id,))
        await self.db.commit()

    async def last_wheel_spin(self, user_id: int) -> str | None:
        cur = await self.db.execute(
            "SELECT spun_at FROM wheel_spins WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        )
        row = await cur.fetchone()
        return str(row["spun_at"]) if row and row["spun_at"] else None

    async def log_wheel_spin(
        self,
        user_id: int,
        prize_id: int | None,
        product_id: int,
        title: str,
        chance: float,
    ) -> int:
        cur = await self.db.execute(
            "INSERT INTO wheel_spins (user_id, prize_id, product_id, title, chance) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, prize_id, product_id, title, chance),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def log_wheel_order(
        self, user_id: int, username: str | None, product: Product, payload: str
    ) -> int:
        """Приз из барабана попадает в историю как оплаченный заказ на 0 ⭐."""
        cur = await self.db.execute(
            "INSERT INTO orders "
            "(user_id, username, product_id, title, amount, payload, status, charge_id, paid_at) "
            "VALUES (?, ?, ?, ?, 0, ?, 'paid', 'wheel', datetime('now'))",
            (user_id, username, product.id, product.title, payload),
        )
        await self.db.commit()
        return int(cur.lastrowid)

    async def wheel_wins(self, limit: int = 10) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT s.*, u.username, u.first_name FROM wheel_spins s "
            "LEFT JOIN users u ON u.id = s.user_id ORDER BY s.id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in await cur.fetchall()]

    # ---------------- конкурс ----------------
    async def _contest_setting(self, key: str, default: str) -> str:
        cur = await self.db.execute(
            "SELECT value FROM contest_settings WHERE key = ?", (key,)
        )
        row = await cur.fetchone()
        return str(row["value"]) if row and row["value"] is not None else default

    async def contest_round(self) -> int:
        raw = await self._contest_setting("contest_round", "1")
        try:
            value = int(raw)
        except ValueError:
            value = 1
        return max(1, value)

    async def contest_prize(self) -> int:
        raw = await self._contest_setting("contest_prize", str(DEFAULT_PRIZE_TOKENS))
        try:
            value = int(raw)
        except ValueError:
            value = DEFAULT_PRIZE_TOKENS
        return value if value > 0 else DEFAULT_PRIZE_TOKENS

    async def set_contest_prize(self, tokens: int) -> int:
        value = max(1, int(tokens))
        await self.db.execute(
            "INSERT INTO contest_settings (key, value) VALUES ('contest_prize', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(value),),
        )
        await self.db.commit()
        return value

    async def contest_enter(self, user_id: int, round_no: int | None = None) -> bool:
        """Билет в текущий раунд. False — уже участвует (UNIQUE round+user)."""
        round_no = await self.contest_round() if round_no is None else int(round_no)
        cur = await self.db.execute(
            "INSERT OR IGNORE INTO contest_entries (round, user_id) VALUES (?, ?)",
            (round_no, int(user_id)),
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def contest_entered(
        self, user_id: int, round_no: int | None = None
    ) -> bool:
        round_no = await self.contest_round() if round_no is None else int(round_no)
        cur = await self.db.execute(
            "SELECT 1 FROM contest_entries WHERE round = ? AND user_id = ? LIMIT 1",
            (round_no, int(user_id)),
        )
        return await cur.fetchone() is not None

    async def contest_entry_count(self, round_no: int | None = None) -> int:
        round_no = await self.contest_round() if round_no is None else int(round_no)
        cur = await self.db.execute(
            "SELECT COUNT(*) FROM contest_entries WHERE round = ?", (round_no,)
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def contest_entries(
        self, round_no: int | None = None, limit: int = 0
    ) -> list[dict[str, object]]:
        """Участники раунда по порядку билетов. limit<=0 — все (для розыгрыша)."""
        round_no = await self.contest_round() if round_no is None else int(round_no)
        sql = (
            "SELECT e.id, e.round, e.user_id, e.entered_at, "
            "u.username, u.first_name "
            "FROM contest_entries e LEFT JOIN users u ON u.id = e.user_id "
            "WHERE e.round = ? ORDER BY e.id"
        )
        args: list[object] = [round_no]
        if limit and limit > 0:
            sql += " LIMIT ?"
            args.append(min(int(limit), 5000))
        cur = await self.db.execute(sql, args)
        return [dict(r) for r in await cur.fetchall()]

    async def recent_contest_winners(self, limit: int = 5) -> list[dict[str, object]]:
        cur = await self.db.execute(
            "SELECT * FROM contest_winners ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 50)),),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def contest_draw_finish(
        self,
        round_no: int,
        winner: dict[str, object],
        prize_tokens: int,
        drawn_by: int | None,
    ) -> bool:
        """Закрывает раунд: победитель, приз на баланс, новый раунд.

        Всё одной транзакцией. Переход раунда условный (WHERE value = старый),
        поэтому двойной тап или два админа не начислят приз дважды.
        """
        winner_id = int(winner["user_id"])
        username = winner.get("username")
        first_name = winner.get("first_name")
        prize = max(1, int(prize_tokens))
        cur = await self.db.execute(
            "UPDATE contest_settings SET value = ? "
            "WHERE key = 'contest_round' AND value = ?",
            (str(int(round_no) + 1), str(int(round_no))),
        )
        if cur.rowcount <= 0:
            await self.db.commit()
            return False
        await self.db.execute(
            "INSERT INTO contest_winners "
            "(round, user_id, username, first_name, prize_tokens, drawn_by) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (int(round_no), winner_id, username, first_name, prize, drawn_by),
        )
        await self.db.execute(
            "INSERT INTO users (id, username, first_name, balance) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "balance = users.balance + excluded.balance, "
            "username = COALESCE(excluded.username, users.username), "
            "first_name = COALESCE(excluded.first_name, users.first_name)",
            (winner_id, username, first_name, prize),
        )
        await self.db.execute(
            "INSERT INTO token_ledger (user_id, delta, kind, note) "
            "VALUES (?, ?, 'contest', ?)",
            (winner_id, prize, f"конкурс #{int(round_no)}"),
        )
        await self.db.commit()
        return True


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
