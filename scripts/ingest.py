from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from common import ROOT, get_client, settings, require_vector_store

MANIFEST = ROOT / "storage" / "ingestion_manifest.json"
ALLOWED = {".pdf", ".txt"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest() -> dict:
    if not MANIFEST.exists():
        return {"files": {}}
    try:
        payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
        if not isinstance(payload.get("files"), dict):
            return {"files": {}}
        return payload
    except (OSError, json.JSONDecodeError):
        raise RuntimeError(f"Не удалось прочитать манифест {MANIFEST}; проверьте файл вручную")


def save_manifest(payload: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    temp = MANIFEST.with_suffix(".json.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(MANIFEST)


def upload_one(path: Path, *, force: bool = False, wait: bool = True) -> tuple[bool, str]:
    require_vector_store()
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.suffix.lower() not in ALLOWED:
        raise ValueError(f"Формат не поддерживается: {path.name}; разрешены PDF и TXT")
    if path.stat().st_size > settings.max_upload_bytes:
        raise ValueError(f"Файл превышает MAX_UPLOAD_BYTES ({settings.max_upload_bytes} байт): {path.name}")

    digest = sha256_file(path)
    manifest = load_manifest()
    existing = manifest["files"].get(digest)
    if existing and not force:
        return False, f"Пропуск (уже загружен): {path.name} → {existing.get('file_id', 'unknown')}"

    client = get_client()
    print(f"Загрузка: {path.name}")
    with path.open("rb") as stream:
        uploaded = client.files.create(file=(path.name, stream), purpose="assistants")
    print(f"  Файл Yandex ID: {uploaded.id}")
    linked = client.vector_stores.files.create(
        vector_store_id=settings.vector_store_id,
        file_id=uploaded.id,
        chunking_strategy={
            "type": "static",
            "static": {
                "max_chunk_size_tokens": settings.chunk_size_tokens,
                "chunk_overlap_tokens": settings.chunk_overlap_tokens,
            },
        },
    )
    status = getattr(linked, "status", "unknown")
    if wait:
        deadline = time.monotonic() + settings.ingestion_wait_seconds
        while status not in {"completed", "failed", "cancelled"} and time.monotonic() < deadline:
            time.sleep(3)
            linked = client.vector_stores.files.retrieve(uploaded.id, vector_store_id=settings.vector_store_id)
            status = getattr(linked, "status", "unknown")
            print(f"  Индексация: {status}")
    if status == "failed":
        last_error = getattr(linked, "last_error", None)
        try:
            client.vector_stores.files.delete(uploaded.id, vector_store_id=settings.vector_store_id)
            client.files.delete(uploaded.id)
        except Exception as cleanup_error:
            print(f"  Предупреждение: автоматическая очистка не выполнена: {cleanup_error}")
        raise RuntimeError(f"Индексация завершилась ошибкой для {path.name}: {last_error}")

    manifest["files"][digest] = {
        "filename": path.name,
        "source_path": str(path.resolve()),
        "sha256": digest,
        "file_id": uploaded.id,
        "vector_store_id": settings.vector_store_id,
        "status": status,
        "indexed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if status == "completed" else None,
    }
    save_manifest(manifest)
    if status != "completed":
        return True, f"Отправлен в индекс, текущее состояние: {status}; file_id={uploaded.id}. Повторная загрузка по хешу будет пропущена."
    return True, f"Готово: {path.name} → {uploaded.id}"
