from __future__ import annotations

import argparse

from common import get_client, settings, write_env_value


def main() -> int:
    parser = argparse.ArgumentParser(description="Создать Vector Store в Yandex AI Studio")
    parser.add_argument("--name", default="rag_knowledge_base")
    parser.add_argument("--no-save", action="store_true", help="Не записывать VECTOR_STORE_ID в .env")
    args = parser.parse_args()
    settings.validate_yandex(require_vector_store=False)
    client = get_client()
    store = client.vector_stores.create(name=args.name)
    print(f"Создан Vector Store: {store.id}")
    if not args.no_save:
        write_env_value("VECTOR_STORE_ID", store.id)
        print("VECTOR_STORE_ID записан в .env")
        print("При запуске контейнера значение .env будет загружено автоматически.")
    else:
        print(f"Добавьте в .env: VECTOR_STORE_ID={store.id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
