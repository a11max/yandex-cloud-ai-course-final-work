from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Создать резервную копию SQLite и локального манифеста")
    parser.add_argument("--output", type=Path, default=ROOT / "storage" / "backups")
    args = parser.parse_args()
    db_path = Path(os.getenv("DATABASE_PATH", str(ROOT / "storage" / "rag_app.db")))
    args.output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if db_path.exists():
        target_db = args.output / f"rag_app_{stamp}.db"
        source = sqlite3.connect(db_path)
        destination = sqlite3.connect(target_db)
        try:
            source.backup(destination)
        finally:
            destination.close(); source.close()
        print(f"База данных: {target_db}")
    else:
        print("База данных ещё не создана")
    manifest = ROOT / "storage" / "ingestion_manifest.json"
    if manifest.exists():
        target_manifest = args.output / f"ingestion_manifest_{stamp}.json"
        shutil.copy2(manifest, target_manifest)
        print(f"Манифест: {target_manifest}")
    print("В резервную копию не включаются .env и API-ключи.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
