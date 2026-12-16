from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import ROOT, init_db
from app.database import query_all


def main() -> int:
    parser = argparse.ArgumentParser(description="Отчёт по запросам и потреблению токенов")
    parser.add_argument("--login", help="Показать одного пользователя")
    parser.add_argument("--days", type=int, default=30, help="Период в днях, по умолчанию 30")
    parser.add_argument("--csv", type=Path, help="Сохранить детализацию в CSV")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("--days должен быть >= 1")
    init_db()
    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).isoformat()
    where = "WHERE e.created_at>=?"
    params: list = [since]
    if args.login:
        where += " AND u.login=? COLLATE NOCASE"
        params.append(args.login)
    rows = query_all(
        f"SELECT u.login,u.display_name,COUNT(*) AS requests,SUM(CASE WHEN e.status='success' THEN 1 ELSE 0 END) AS success,"
        f"SUM(e.input_tokens) AS input_tokens,SUM(e.output_tokens) AS output_tokens,SUM(e.total_tokens) AS total_tokens "
        f"FROM usage_events e JOIN users u ON u.id=e.user_id {where} GROUP BY u.id ORDER BY total_tokens DESC",
        tuple(params),
    )
    print(f"Период: последние {args.days} дней")
    print("Пользователь\tЗапросы\tУспешно\tВходные токены\tВыходные токены\tВсего токенов")
    for row in rows:
        print(f"{row['login']}\t{row['requests']}\t{row['success']}\t{row['input_tokens'] or 0}\t{row['output_tokens'] or 0}\t{row['total_tokens'] or 0}")
    if args.csv:
        details = query_all(
            f"SELECT u.login,e.created_at,e.status,e.model,e.input_tokens,e.output_tokens,e.total_tokens,e.duration_ms,e.error_code "
            f"FROM usage_events e JOIN users u ON u.id=e.user_id {where} ORDER BY e.created_at DESC",
            tuple(params),
        )
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(details[0].keys()) if details else ["login","created_at","status","model","input_tokens","output_tokens","total_tokens","duration_ms","error_code"])
            writer.writeheader()
            writer.writerows([dict(row) for row in details])
        print(f"\nCSV сохранён: {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
