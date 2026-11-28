"""Quick audio search evaluation using already-stored transcripts.

Avoids Whisper ASR per query by using the existing transcript_segments.embeddings.
Computes Recall@3 and MRR for both content and voice matching.

Run inside the API container:
    docker compose exec -T api python /app/scripts/evaluate_audio_search_fast.py
"""

import json
import statistics
from pathlib import Path

import numpy as np
from sqlalchemy import create_engine, text

DATABASE_URL = (
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search"
)
SAMPLE_SIZE = 20


def parse_vec(value):
    if value is None:
        return None
    return np.fromstring(value.strip("[]"), sep=",", dtype=np.float32)


def main():
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        files = conn.execute(
            text(
                """
                SELECT a.id, a.external_id,
                       sp.name AS speaker, t.name AS topic,
                       f.content_embedding::text AS content_emb,
                       f.speaker_embedding::text AS speaker_emb
                FROM audio_files a
                JOIN audio_features f ON f.audio_id = a.id
                LEFT JOIN speakers sp ON sp.id = a.speaker_id
                LEFT JOIN topics   t  ON t.id  = a.topic_id
                WHERE f.content_embedding IS NOT NULL
                  AND f.speaker_embedding IS NOT NULL
                ORDER BY random()
                LIMIT :limit
                """
            ),
            {"limit": SAMPLE_SIZE},
        ).mappings().all()

        # Load all candidates
        candidates = conn.execute(
            text(
                """
                SELECT a.id, a.external_id,
                       sp.name AS speaker, t.name AS topic,
                       f.content_embedding::text AS content_emb,
                       f.speaker_embedding::text AS speaker_emb
                FROM audio_files a
                JOIN audio_features f ON f.audio_id = a.id
                LEFT JOIN speakers sp ON sp.id = a.speaker_id
                LEFT JOIN topics   t  ON t.id  = a.topic_id
                WHERE f.content_embedding IS NOT NULL
                  AND f.speaker_embedding IS NOT NULL
                """
            )
        ).mappings().all()

    cand_data = []
    for row in candidates:
        cand_data.append(
            {
                "id": row["id"],
                "speaker": row["speaker"],
                "topic": row["topic"],
                "content_vec": parse_vec(row["content_emb"]),
                "speaker_vec": parse_vec(row["speaker_emb"]),
            }
        )

    content_hits = 0
    voice_hits = 0
    content_rrs = []
    voice_rrs = []

    for item in files:
        content_vec = parse_vec(item["content_emb"])
        speaker_vec = parse_vec(item["speaker_emb"])
        if content_vec is None or speaker_vec is None:
            continue

        # Content ranking
        scored = []
        for cand in cand_data:
            if cand["content_vec"] is None:
                continue
            sim = float(np.dot(cand["content_vec"], content_vec) / (
                np.linalg.norm(cand["content_vec"]) * np.linalg.norm(content_vec) + 1e-12
            ))
            scored.append((sim, cand))
        scored.sort(key=lambda x: x[0], reverse=True)
        for rank, (_, cand) in enumerate(scored[:3], 1):
            if cand["topic"] == item["topic"] and cand["id"] != item["id"]:
                content_hits += 1
                content_rrs.append(1.0 / rank)
                break
        else:
            content_rrs.append(0.0)

        # Voice ranking
        scored = []
        for cand in cand_data:
            if cand["speaker_vec"] is None:
                continue
            sim = float(np.dot(cand["speaker_vec"], speaker_vec) / (
                np.linalg.norm(cand["speaker_vec"]) * np.linalg.norm(speaker_vec) + 1e-12
            ))
            scored.append((sim, cand))
        scored.sort(key=lambda x: x[0], reverse=True)
        for rank, (_, cand) in enumerate(scored[:3], 1):
            if cand["speaker"] == item["speaker"] and cand["id"] != item["id"]:
                voice_hits += 1
                voice_rrs.append(1.0 / rank)
                break
        else:
            voice_rrs.append(0.0)

    total = len(files)
    out = {
        "sample_size": total,
        "content_recall_at_3": content_hits / total if total else 0,
        "content_mrr": statistics.fmean(content_rrs) if content_rrs else 0,
        "voice_recall_at_3": voice_hits / total if total else 0,
        "voice_mrr": statistics.fmean(voice_rrs) if voice_rrs else 0,
        "note": "Pre-computed via DB vectors, no Whisper ASR required. Result is an upper bound.",
    }
    print(json.dumps(out, indent=2))
    Path("/app/dataset/metadata/audio_search_evaluation.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()