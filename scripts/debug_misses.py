"""Debug helper: re-run only the 4 candidate-miss files and print full top-3 content matches."""
import argparse
import time
import json
from pathlib import Path
import requests
import psycopg

DATABASE_URL = "postgresql://audio_user:audio_password@db:5432/audio_search"
API_ROOT = "http://localhost:8000"
TOP_K = 3
DATASET_ROOT = Path("/app/dataset")

CANDIDATES = [
    "AnnaDeavereSmith_2005",
    "EmmanuelJal_2009G",
    "DavidGallo_2007",
    "AshrafGhani_2005G",
]


def main():
    conn = psycopg.connect(DATABASE_URL, connect_timeout=10)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT a.id, a.external_id, a.title, a.relative_path,
                   sp.name AS speaker, t.name AS topic
            FROM audio_files a
            LEFT JOIN speakers sp ON sp.id = a.speaker_id
            LEFT JOIN topics    t  ON t.id  = a.topic_id
            WHERE a.external_id = ANY(%s)
            """,
            (CANDIDATES,),
        )
        cols = [d.name for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    conn.close()

    print(f"loaded {len(rows)} candidates")
    for item in rows:
        path = DATASET_ROOT / item["relative_path"]
        print(f"\n=== {item['external_id']}  expected_topic={item['topic']}  speaker={item['speaker']} ===")
        print(f"  file = {path}")
        if not path.exists():
            print("  !! file missing on disk, skip")
            continue
        t0 = time.time()
        with path.open("rb") as f:
            resp = requests.post(
                f"{API_ROOT}/api/search-audio",
                files={"file": (path.name, f, "audio/mpeg")},
                timeout=300,
            )
        ms = (time.time() - t0) * 1000
        if resp.status_code != 200:
            print(f"  HTTP {resp.status_code}: {resp.text[:200]}")
            continue
        payload = resp.json()
        expected = item["topic"]
        print(f"  latency = {ms:.0f} ms")
        print(f"  content_matches (top-{TOP_K}):")
        hit_at = []
        for rank, m in enumerate(payload["content_matches"], 1):
            mark = "  HIT" if m.get("topic") == expected else ""
            print(f"    {rank}. {m.get('external_id')}  topic={m.get('topic')}  score={m.get('score'):.3f}{mark}")
            if m.get("topic") == expected:
                hit_at.append(rank)
        print(f"  voice_matches (top-{TOP_K}):")
        for rank, m in enumerate(payload["voice_matches"], 1):
            mark = "  HIT" if m.get("speaker") == item["speaker"] else ""
            print(f"    {rank}. {m.get('external_id')}  speaker={m.get('speaker')}  score={m.get('score'):.3f}{mark}")
        if hit_at:
            print(f"  >> content HIT at rank(s) {hit_at}")
        else:
            print("  >> content MISS (no matching topic in top-3)")


if __name__ == "__main__":
    main()