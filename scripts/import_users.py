from __future__ import annotations

import argparse
import csv
import secrets
from datetime import datetime, timezone
from pathlib import Path

from common import ROOT, init_db
from app.config import settings
from app.config import settings
from app.database import transaction, query_one
from app.security import hash_password

REQUIRED = {"login", "display_name", "daily_limit", "monthly_limit", "monthly_token_limit", "is_active"}
LOGIN_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


def parse_bool(value: str) -> bool:
    normalized = (value or "true").strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Некорректное значение is_active: {value}")


def parse_optional_int(value: str):
    value = (value or "").strip()
    if not value:
        return None
    number = int(value)
    if number < 1:
        raise ValueError("Лимиты должны быть положительными числами")
    return number


def read_users(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing = REQUIRED - fields
        if missing:
            raise ValueError("В CSV отсутствуют столбцы: " + ", ".join(sorted(missing)))
        result = []
        seen = set()
        for line_no, row in enumerate(reader, start=2):
            login = (row.get("login") or "").strip()
            if not 3 <= len(login) <= 64 or any(ch not in LOGIN_CHARS for ch in login):
                raise ValueError(f"Строка {line_no}: логин должен быть длиной 3–64 символа и содержать только латиницу, цифры, точку, дефис или подчёркивание")
            if login.casefold() in seen:
                raise ValueError(f"Строка {line_no}: повторяющийся логин {login}")
            seen.add(login.casefold())
            result.append({
                "login": login,
                "display_name": (row.get("display_name") or login).strip() or login,
                "daily_limit": parse_optional_int(row.get("daily_limit", "")) or settings.default_daily_limit,
                "monthly_limit": parse_optional_int(row.get("monthly_limit", "")) or settings.default_monthly_limit,
                "monthly_token_limit": parse_optional_int(row.get("monthly_token_limit", "")),
                "is_active": parse_bool(row.get("is_active", "true")),
            })
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Импорт пользователей из CSV. Пароли генерируются автоматически.")
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Проверить CSV без изменения базы данных")
    parser.add_argument("--generate-passwords", action="store_true", help="Создать временные пароли и сохранить их в защищённый CSV-файл")
    parser.add_argument("--update-existing", action="store_true", help="Обновить отображаемое имя, квоты и статус существующих пользователей; пароль не изменяется")
    args = parser.parse_args()

    if not args.csv_file.is_file():
        parser.error(f"Файл не найден: {args.csv_file}")
    users = read_users(args.csv_file)
    init_db()
    with transaction() as conn:
        existing = {row[0].casefold() for row in conn.execute("SELECT login FROM users").fetchall()}

    new_count = sum(u["login"].casefold() not in existing for u in users)
    update_count = len(users) - new_count
    print(f"Проверка завершена: строк={len(users)}, новых={new_count}, существующих={update_count}")
    if args.dry_run:
        for user in users:
            status = "новый" if user["login"].casefold() not in existing else ("обновление" if args.update_existing else "пропуск")
            print(f"  {user['login']}: {status}; дневной лимит={user['daily_limit']}; месячный лимит={user['monthly_limit']}")
        return 0
    if not args.generate_passwords:
        parser.error("Для реального импорта укажите --generate-passwords")

    credentials = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    created = updated = skipped = 0
    with transaction(immediate=True) as conn:
        for user in users:
            old = conn.execute("SELECT id FROM users WHERE login=? COLLATE NOCASE", (user["login"],)).fetchone()
            if old:
                if not args.update_existing:
                    skipped += 1
                    continue
                conn.execute(
                    "UPDATE users SET display_name=?,daily_limit=?,monthly_limit=?,monthly_token_limit=?,is_active=?,updated_at=? WHERE id=?",
                    (user["display_name"], user["daily_limit"], user["monthly_limit"], user["monthly_token_limit"], int(user["is_active"]), now, old["id"]),
                )
                if not user["is_active"]:
                    conn.execute("UPDATE sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, old["id"]))
                updated += 1
                continue
            temporary_password = secrets.token_urlsafe(16)
            conn.execute(
                "INSERT INTO users(login,display_name,password_hash,must_change_password,is_active,daily_limit,monthly_limit,monthly_token_limit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (user["login"], user["display_name"], hash_password(temporary_password), 1, int(user["is_active"]), user["daily_limit"], user["monthly_limit"], user["monthly_token_limit"], now, now),
            )
            credentials.append({"login": user["login"], "display_name": user["display_name"], "temporary_password": temporary_password})
            created += 1
        conn.execute(
            "INSERT INTO audit_events(event_type,subject,details,created_at) VALUES(?,?,?,?)",
            ("users_import", str(args.csv_file.name), f"created={created}; updated={updated}; skipped={skipped}", now),
        )

    if credentials:
        output_dir = settings.database_path.parent
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / f"credentials_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with output.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["login", "display_name", "temporary_password"])
            writer.writeheader()
            writer.writerows(credentials)
        output.chmod(0o600)
        print(f"Временные пароли записаны в {output}")
        print("Передайте пароли пользователям безопасным способом и удалите файл после передачи.")
    print(f"Готово: создано={created}, обновлено={updated}, пропущено={skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
