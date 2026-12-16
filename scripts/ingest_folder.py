from __future__ import annotations

import argparse
from pathlib import Path

from ingest import ALLOWED, upload_one
from app.config import settings


from app.document_ingestion import discover_knowledge_files


def main() -> int:
    parser = argparse.ArgumentParser(description="Массово добавить PDF/TXT из каталога в Vector Store")
    parser.add_argument("--dir", type=Path, default=Path("data"), help="Каталог с документами (по умолчанию ./data)")
    parser.add_argument("--recursive", action="store_true", help="Искать документы во вложенных каталогах")
    parser.add_argument("--force", action="store_true", help="Повторно загружать даже ранее индексированные файлы")
    parser.add_argument("--no-wait", action="store_true", help="Не ждать завершения индексации каждого файла")
    args = parser.parse_args()
    if not args.dir.is_dir():
        parser.error(f"Каталог не найден: {args.dir}")
    files = discover_knowledge_files(args.dir, recursive=args.recursive, allowed=ALLOWED)
    if not files:
        print(f"В {args.dir} не найдены PDF/TXT файлы")
        return 0
    print(f"Найдено документов: {len(files)}")
    success = skipped = errors = 0
    for path in files:
        try:
            changed, message = upload_one(path, force=args.force, wait=not args.no_wait)
            print(message)
            if changed: success += 1
            else: skipped += 1
        except Exception as exc:
            errors += 1
            print(f"ОШИБКА {path.name}: {exc}")
    print(f"Итог: добавлено/отправлено={success}, пропущено={skipped}, ошибок={errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
