from __future__ import annotations

import argparse
import json

from common import ROOT, get_client, require_vector_store, settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Удалить документ из Vector Store")
    parser.add_argument("file_id", help="ID файла в Yandex AI Studio")
    parser.add_argument("--delete-cloud-file", action="store_true", help="Дополнительно удалить исходный файл из Files API")
    parser.add_argument("--yes", action="store_true", help="Не запрашивать подтверждение")
    args = parser.parse_args()
    require_vector_store()
    if not args.yes:
        answer = input(f"Удалить {args.file_id} из Vector Store {settings.vector_store_id}? [y/N] ")
        if answer.strip().lower() not in {"y", "yes", "д", "да"}:
            print("Отменено")
            return 0
    client = get_client()
    result = client.vector_stores.files.delete(args.file_id, vector_store_id=settings.vector_store_id)
    print(f"Удаление из индекса: {getattr(result, 'deleted', True)}")
    if args.delete_cloud_file:
        client.files.delete(args.file_id)
        print("Файл также удалён из Files API")
    manifest_path = ROOT / "storage" / "ingestion_manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            before = len(manifest.get("files", {}))
            manifest["files"] = {key: value for key, value in manifest.get("files", {}).items() if value.get("file_id") != args.file_id}
            if len(manifest["files"]) != before:
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                print("Локальная запись удалена из ingestion_manifest.json")
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Предупреждение: не удалось обновить локальный manifest: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
