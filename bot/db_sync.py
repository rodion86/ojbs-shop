"""Сохранность базы: снимок SQLite коммитится в репозиторий по таймеру.

actions/cache пишется только при успешном завершении рана. Отмена, падение
раннера или просто перезапуск забирают всё, что админ успел наменять:
товары, фото, цены. Поэтому база едет в git — коммит переживает отмену.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bot.database import Repo

log = logging.getLogger("ojbs.sync")

DEFAULT_INTERVAL = 600.0
GIT_TIMEOUT = 90


def enabled() -> bool:
    return os.getenv("DB_SYNC", "0").strip() == "1"


def interval() -> float:
    raw = os.getenv("DB_SYNC_SECONDS", "").strip()
    if not raw:
        return DEFAULT_INTERVAL
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_INTERVAL
    return max(60.0, value)


def _git(*args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, f"{type(exc).__name__}: {exc}"
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def _snapshot_target(db_path: Path) -> tuple[list[str], str]:
    """Где лежит git базы и путь файла внутри него.

    В облаке база живёт в отдельном приватном репозитории (DB_GIT_DIR=data),
    локально — в корне проекта. Путь для git всегда относительный.
    """
    raw = os.getenv("DB_GIT_DIR", "").strip()
    if not raw:
        return [], str(db_path).replace("\\", "/")
    base = Path(raw).resolve()
    try:
        rel = db_path.resolve().relative_to(base)
    except ValueError:
        rel = Path(db_path.name)
    return ["-C", str(base)], str(rel).replace("\\", "/")


def _push_snapshot(db_path: Path) -> str:
    """Синхронная часть: staging, commit, rebase, push. Крутится в executor."""
    if not db_path.exists():
        return "нет файла базы"

    base, rel = _snapshot_target(db_path)
    branch = os.getenv("GIT_BRANCH", "main")

    rc, out = _git(*base, "add", "-f", rel)
    if rc != 0:
        return f"git add: {out}"

    rc, _ = _git(*base, "diff", "--staged", "--quiet")
    if rc == 0:
        return "изменений нет"

    _git(*base, "config", "user.name", "ojbs-bot")
    _git(*base, "config", "user.email", "bot@users.noreply.github.com")
    rc, out = _git(*base, "commit", "-m", "data: shop db snapshot [skip ci]")
    if rc != 0:
        return f"git commit: {out}"

    # Своя база важнее чужой: при конфликте оставляем локальную версию.
    _git(*base, "pull", "--rebase", "--autostash", "-X", "ours", "origin", branch)

    rc, out = _git(*base, "push", "origin", f"HEAD:{branch}")
    if rc != 0:
        _git(*base, "pull", "--rebase", "--autostash", "-X", "ours", "origin", branch)
        rc, out = _git(*base, "push", "origin", f"HEAD:{branch}")
        if rc != 0:
            return f"git push: {out}"
    return "закоммичено"


async def snapshot(repo: Repo, db_path: Path) -> str:
    """Сливает WAL в основной файл и коммитит снимок."""
    try:
        await repo.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        await repo.db.commit()
    except Exception as exc:  # noqa: BLE001 - чекпоинт не должен ронять бота
        log.warning("wal_checkpoint не прошёл: %s", exc)
    return await asyncio.to_thread(_push_snapshot, db_path)


async def loop(repo: Repo, db_path: Path, every: float) -> None:
    log.info("автоснимок базы каждые %.0f с -> %s", every, db_path)
    while True:
        await asyncio.sleep(every)
        try:
            result = await snapshot(repo, db_path)
            log.info("снимок базы: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - сеть/гит могут падать, живём дальше
            log.warning("снимок базы упал: %s", exc)


def start(repo: Repo, db_path: Path) -> asyncio.Task[None] | None:
    if not enabled():
        log.info("DB_SYNC выключен — база только в файле")
        return None
    return asyncio.create_task(loop(repo, db_path, interval()))
