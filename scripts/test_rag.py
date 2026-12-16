from __future__ import annotations

import argparse

from common import settings
from app.rag_service import ask


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить RAG-запрос к настроенному Vector Store")
    parser.add_argument("question", nargs="?", default="Кратко опиши основные темы документов в базе знаний.")
    args = parser.parse_args()
    settings.validate_yandex(require_vector_store=True)
    result = ask(args.question)
    print("\nОТВЕТ\n")
    print(result["text"])
    print("\nИСТОЧНИКИ")
    for source in result["sources"]:
        print("-", source["filename"])
    print(f"\nТокены: вход={result['input_tokens']}, выход={result['output_tokens']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
