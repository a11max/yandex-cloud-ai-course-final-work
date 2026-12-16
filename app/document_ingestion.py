from __future__ import annotations

from pathlib import Path

from app.config import settings


def discover_knowledge_files(
    directory: Path,
    recursive: bool = False,
    allowed: set[str] | None = None,
    labs_dir: Path | None = None,
) -> list[Path]:
    """List knowledge-base files, excluding the dedicated lab-code repository."""
    allowed_suffixes = allowed or {".pdf", ".txt"}
    iterator = directory.rglob("*") if recursive else directory.iterdir()
    labs_root = (labs_dir or settings.labs_dir).resolve()
    selected: list[Path] = []
    for path in iterator:
        if not path.is_file() or path.suffix.lower() not in allowed_suffixes:
            continue
        resolved = path.resolve()
        if resolved == labs_root or labs_root in resolved.parents:
            continue
        selected.append(path)
    return sorted(selected)
