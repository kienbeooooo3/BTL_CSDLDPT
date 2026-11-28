"""Mở rộng bộ đặc trưng âm thanh từ 6 lên 14 đặc trưng.

Pipeline:
  1. Chạy SQL migration để thêm 12 cột mới vào audio_features.
  2. Chạy lại extract_audio_features.py với --force để ghi đè toàn bộ
     các dòng hiện có, bổ sung các cột mới (formants, voice quality,
     spectral extensions).

Chạy trong docker container API:
    docker compose exec -T api python /app/scripts/run_extend_features.py
"""

import os
import subprocess
import sys
from pathlib import Path

import psycopg
from sqlalchemy import create_engine, text


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
SCRIPTS_DIR = Path(__file__).resolve().parent
MIGRATION_SQL = SCRIPTS_DIR / "extend_audio_features.sql"


def run_migration():
    """Áp dụng schema migration: thêm 12 cột mới và 2 index HNSW."""
    print("[stage] applying migration extend_audio_features.sql", flush=True)
    conninfo = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
    sql = MIGRATION_SQL.read_text(encoding="utf-8")
    with psycopg.connect(conninfo, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
    print("[stage] migration applied", flush=True)


def report_before():
    """In số dòng audio_features và số cột acoustic hiện tại."""
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        n_total = conn.execute(text("SELECT COUNT(*) FROM audio_features")).scalar_one()
        n_new = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM audio_features
                WHERE formant_f1_hz IS NOT NULL
                  AND jitter_pct IS NOT NULL
                """
            )
        ).scalar_one()
    print(
        f"[stage] audio_features has {n_total} rows, "
        f"{n_new} rows already have the new voice-quality columns",
        flush=True,
    )
    return n_total, n_new


def run_extraction(force: bool = True):
    """Chạy lại extract_audio_features.py để bổ sung cột mới."""
    cmd = [sys.executable, str(SCRIPTS_DIR / "extract_audio_features.py")]
    if force:
        cmd.append("--force")
    print(f"[stage] running: {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def main():
    run_migration()
    n_total, _ = report_before()
    run_extraction(force=True)
    n_total_after, n_new_after = report_before()
    print(
        f"[done] {n_total_after}/{n_total} rows re-extracted "
        f"with 14 acoustic features.",
        flush=True,
    )


if __name__ == "__main__":
    main()