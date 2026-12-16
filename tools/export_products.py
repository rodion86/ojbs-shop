"""Выгружает каталог из SQLite в docs/products.json.

Использование:
    python tools/export_products.py                # data/shop.db -> docs/products.json
    python tools/export_products.py --db путь.db --out docs/products.json
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

QUERY_HEAD = """
SELECT p.id,
       p.category_slug,
       p.title,
       p.description,
       p.price_stars,
       {tokens} AS price_tokens,
       p.stock,
       p.active,
       c.title AS category_title,
       c.emoji
FROM products p
JOIN categories c ON c.slug = p.category_slug
WHERE p.active = 1
ORDER BY c.sort, p.sort, p.id
"""


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(root / "data" / "shop.db"))
    ap.add_argument("--out", default=str(root / "docs" / "products.json"))
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise SystemExit(f"нет базы: {db_path}")

    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(products)").fetchall()}
    tokens_expr = (
        "CASE WHEN p.price_tokens > 0 THEN p.price_tokens ELSE p.price_stars * 2 END"
        if "price_tokens" in cols
        else "p.price_stars * 2"
    )
    rows = [dict(r) for r in con.execute(QUERY_HEAD.format(tokens=tokens_expr)).fetchall()]
    con.close()

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "shop": "click one",
        "products": rows,
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"записано {len(rows)} позиций -> {out}")


if __name__ == "__main__":
    main()
