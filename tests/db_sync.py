"""Проверка снимка базы: локальный bare-remote, коммит и push без сети."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "x")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import db_sync  # noqa: E402
from bot.database import Repo  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout.strip()


async def main() -> None:
    root = Path(tempfile.mkdtemp())
    remote = root / "remote.git"
    work = root / "work"
    remote.mkdir()
    work.mkdir()

    git(remote, "init", "--bare", "--initial-branch=main")
    git(work, "init", "--initial-branch=main")
    git(work, "config", "user.name", "test")
    git(work, "config", "user.email", "test@example.com")
    git(work, "remote", "add", "origin", str(remote))

    db_path = work / "data" / "shop.db"
    repo = Repo(db_path)
    await repo.connect()
    (work / "README.md").write_text("x\n", encoding="utf-8")
    git(work, "add", "README.md")
    git(work, "commit", "-m", "init")
    git(work, "push", "-u", "origin", "main")

    # 1. новая база -> должен появиться коммит
    cwd = os.getcwd()
    os.chdir(work)
    try:
        first = await db_sync.snapshot(repo, db_path)
        assert first == "закоммичено", first
        print("1 commit:", first)

        # 2. без изменений -> не плодим коммиты
        second = await db_sync.snapshot(repo, db_path)
        assert second == "изменений нет", second
        print("2 noop:", second)

        # 3. правим данные -> снова коммит
        await repo.add_category("rare", "Редкое", "💎")
        await repo.db.commit()
        third = await db_sync.snapshot(repo, db_path)
        assert third == "закоммичено", third
        print("3 commit:", third)
    finally:
        os.chdir(cwd)

    # 4. данные доехали до remote: клонируем и читаем
    clone = root / "clone"
    subprocess.run(["git", "clone", str(remote), str(clone)], capture_output=True, check=True)
    check = Repo(clone / "data" / "shop.db")
    await check.connect()
    slugs = {c.slug for c in await check.categories()}
    assert "rare" in slugs, slugs
    products = await check.products()
    assert len(products) >= 5, len(products)
    print("4 remote has data:", len(slugs), "cat /", len(products), "products")
    await check.close()

    await repo.close()
    print("DB SYNC OK")


asyncio.run(main())
