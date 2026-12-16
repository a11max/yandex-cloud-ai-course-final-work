from __future__ import annotations

import argparse

from common import get_client, require_vector_store, settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Показать файлы, прикреплённые к Vector Store")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    require_vector_store()
    page = get_client().vector_stores.files.list(vector_store_id=settings.vector_store_id, limit=min(max(args.limit, 1), 100))
    print(f"Vector Store: {settings.vector_store_id}")
    print(f"Файлов в полученной странице: {len(page.data)}")
    for item in page.data:
        print(f"{item.id}\t{getattr(item, 'status', 'unknown')}\t{getattr(item, 'created_at', '')}")
    if getattr(page, "has_more", False):
        print("Есть дополнительные страницы; используйте --limit или API pagination.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
