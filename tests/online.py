import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_USERNAMES", "x")

sys.path.insert(0, ".")
from bot import keyboards, texts  # noqa: E402
from bot.database import Repo  # noqa: E402


async def main() -> None:
    tmp = Path(tempfile.mkdtemp()) / "shop.db"
    repo = Repo(tmp)
    await repo.connect()

    assert await repo.online() == []
    stats = await repo.activity_stats()
    assert stats == {"online_5": 0, "online_60": 0, "online_1440": 0}, stats

    await repo.ping(111, "fresh", "Свежий")
    await repo.ping(222, None, "БезНика")
    rows = await repo.online(minutes=5)
    assert len(rows) == 2, rows
    assert rows[0]["minutes_ago"] <= 1
    print("ping/online:", [(r["id"], r["minutes_ago"]) for r in rows])

    # старый пользователь не должен попасть в online
    await repo.db.execute(
        "INSERT INTO users (id, username, first_name, last_seen) "
        "VALUES (333, 'old', 'Старый', datetime('now', '-30 minutes'))"
    )
    await repo.db.commit()
    assert len(await repo.online(minutes=5)) == 2
    assert len(await repo.online(minutes=60)) == 3

    stats = await repo.activity_stats()
    assert stats["online_5"] == 2 and stats["online_60"] == 3, stats
    print("activity_stats:", stats)

    panel = await repo.stats()
    assert panel["online_5"] == 2 and panel["users"] == 3
    print("stats merged:", {k: panel[k] for k in ("users", "online_5", "online_60")})

    # ping не затирает старые данные пустым username
    await repo.ping(111, None, None)
    cur = await repo.db.execute("SELECT username, first_name FROM users WHERE id = 111")
    row = await cur.fetchone()
    assert row["username"] == "fresh" and row["first_name"] == "Свежий", dict(row)
    print("ping keeps known fields: ok")

    kb = keyboards.admin_online([(111, "🟢 Свежий · сейчас", "fresh")])
    assert kb.inline_keyboard
    assert "Онлайн" in texts.admin_online_list(rows, stats)
    print("keyboard+text: ok")

    await repo.close()
    print("ONLINE OK")


asyncio.run(main())
