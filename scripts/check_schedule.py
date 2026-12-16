from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.schedule_service import get_schedule, load_schedule  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверка локального Excel-расписания")
    parser.add_argument("--teacher", default="", help="Преподаватель или инициалы")
    parser.add_argument("--group", default="", help="Учебная группа")
    parser.add_argument("--day", default="", help="День недели")
    parser.add_argument("--parity", choices=["all", "odd", "even"], default="all")
    args = parser.parse_args()

    records = load_schedule()
    result = get_schedule(teacher=args.teacher, group=args.group, day=args.day, parity=args.parity)
    print(f"Загружено записей: {len(records)}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
