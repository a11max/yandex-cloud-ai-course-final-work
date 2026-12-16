from __future__ import annotations

import argparse
import secrets
from datetime import datetime, timezone

from common import init_db
from app.database import transaction, query_all, query_one
from app.security import hash_password


def main() -> int:
    parser = argparse.ArgumentParser(description="Управление пользователями RAG-сервиса")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="Показать пользователей")
    p = sub.add_parser("disable", help="Заблокировать пользователя"); p.add_argument("login")
    p = sub.add_parser("enable", help="Разблокировать пользователя"); p.add_argument("login")
    p = sub.add_parser("set-password", help="Установить временный пароль"); p.add_argument("login"); p.add_argument("--password", help="Пароль; если не указан, будет сгенерирован")
    p = sub.add_parser("set-limits", help="Изменить индивидуальные лимиты"); p.add_argument("login"); p.add_argument("--daily", type=int); p.add_argument("--monthly", type=int); p.add_argument("--tokens", type=int, help="Месячная квота токенов; 0 отключает отдельную квоту")
    args = parser.parse_args()
    init_db()

    if args.command == "list":
        rows = query_all("SELECT login,display_name,is_active,daily_limit,monthly_limit,monthly_token_limit,must_change_password FROM users ORDER BY login")
        print("login\tимя\tактивен\tсутки\tмесяц\tтокены\tсмена пароля")
        for r in rows:
            print(f"{r['login']}\t{r['display_name']}\t{bool(r['is_active'])}\t{r['daily_limit']}\t{r['monthly_limit']}\t{r['monthly_token_limit'] or '—'}\t{bool(r['must_change_password'])}")
        return 0

    user = query_one("SELECT id,login FROM users WHERE login=? COLLATE NOCASE", (args.login,))
    if not user:
        parser.error(f"Пользователь не найден: {args.login}")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction(immediate=True) as conn:
        if args.command in {"disable", "enable"}:
            active = 0 if args.command == "disable" else 1
            conn.execute("UPDATE users SET is_active=?,updated_at=? WHERE id=?", (active, now, user["id"]))
            if not active:
                conn.execute("UPDATE sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, user["id"]))
        elif args.command == "set-password":
            password = args.password or secrets.token_urlsafe(16)
            conn.execute("UPDATE users SET password_hash=?,must_change_password=1,updated_at=? WHERE id=?", (hash_password(password), now, user["id"]))
            conn.execute("UPDATE sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, user["id"]))
            print(f"Временный пароль для {user['login']}: {password}")
            print("Передайте его пользователю безопасным способом.")
        elif args.command == "set-limits":
            updates, values = [], []
            if args.daily is not None:
                if args.daily < 1: parser.error("--daily должен быть >= 1")
                updates.append("daily_limit=?"); values.append(args.daily)
            if args.monthly is not None:
                if args.monthly < 1: parser.error("--monthly должен быть >= 1")
                updates.append("monthly_limit=?"); values.append(args.monthly)
            if args.tokens is not None:
                if args.tokens < 0: parser.error("--tokens должен быть >= 0")
                updates.append("monthly_token_limit=?"); values.append(args.tokens or None)
            if not updates: parser.error("Укажите хотя бы один лимит")
            updates.append("updated_at=?"); values.extend([now, user["id"]])
            conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id=?", tuple(values))
        conn.execute("INSERT INTO audit_events(event_type,subject,details,created_at) VALUES(?,?,?,?)", (f"user_{args.command}", user["login"], "changed via CLI", now))
    print("Операция выполнена")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
