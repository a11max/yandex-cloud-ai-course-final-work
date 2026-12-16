from __future__ import annotations

import argparse
from pathlib import Path

from ingest import upload_one


def main() -> int:
    parser = argparse.ArgumentParser(description="Добавить один PDF/TXT в Vector Store")
    parser.add_argument("file", type=Path)
    parser.add_argument("--force", action="store_true", help="Повторно загрузить файл с тем же содержимым")
    parser.add_argument("--no-wait", action="store_true", help="Не ждать завершения индексации")
    args = parser.parse_args()
    changed, message = upload_one(args.file, force=args.force, wait=not args.no_wait)
    print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
