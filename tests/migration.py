import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "x")

sys.path.insert(0, ".")
from bot.database import Repo  # noqa: E402


async def main() -> None:
    src = Path("data/shop.db")
    if not src.exists():
        print("нет data/shop.db — пропускаю")
        return
    tmp = Path(tempfile.mkdtemp()) / "old.db"
    shutil.copy(src, tmp)

    import sqlite3

    con = sqlite3.connect(tmp)
    cols = [r[1] for r in con.execute("PRAGMA table_info(products)")]
    con.close()
    print("до миграции:", "photo_id" in cols, cols)

    repo = Repo(tmp)
    await repo.connect()
    con = sqlite3.connect(tmp)
    cols = [r[1] for r in con.execute("PRAGMA table_info(products)")]
    con.close()
    print("после миграции:", "photo_id" in cols)
    print("товаров:", len(await repo.products()))
    print("категорий:", len(await repo.categories()))
    await repo.close()
    print("MIGRATION OK")


asyncio.run(main())
