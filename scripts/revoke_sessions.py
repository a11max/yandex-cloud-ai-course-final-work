from __future__ import annotations

import argparse
from datetime import datetime, timezone

from common import init_db
from app.database import transaction, query_one


def main() -> int:
    parser = argparse.ArgumentParser(description="Завершить пользовательские сессии")
    parser.add_argument("login", help="Логин пользователя")
    args = parser.parse_args()
    init_db()
    user = query_one("SELECT id,login FROM users WHERE login=? COLLATE NOCASE", (args.login,))
    if not user:
        parser.error("Пользователь не найден")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction(immediate=True) as conn:
        cursor = conn.execute("UPDATE sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, user["id"]))
        count = cursor.rowcount
        conn.execute("INSERT INTO audit_events(event_type,subject,details,created_at) VALUES(?,?,?,?)", ("sessions_revoked", user["login"], f"revoked={count}", now))
    print(f"Завершено сессий: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
