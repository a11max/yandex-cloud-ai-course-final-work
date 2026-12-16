from __future__ import annotations

import argparse
import time

from common import get_client, require_vector_store, settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить состояние индексирования файлов")
    parser.add_argument("--watch", action="store_true", help="Периодически обновлять состояние, пока есть индексация")
    args = parser.parse_args()
    require_vector_store()
    client = get_client()
    while True:
        page = client.vector_stores.files.list(vector_store_id=settings.vector_store_id, limit=100)
        counts = {"completed": 0, "in_progress": 0, "failed": 0, "cancelled": 0, "other": 0}
        print("\nID\tСТАТУС\tОШИБКА")
        for item in page.data:
            status = getattr(item, "status", "other")
            counts[status if status in counts else "other"] += 1
            err = getattr(item, "last_error", None)
            print(f"{item.id}\t{status}\t{err or ''}")
        print("Итого:", counts)
        if not args.watch or counts["in_progress"] == 0:
            break
        time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
