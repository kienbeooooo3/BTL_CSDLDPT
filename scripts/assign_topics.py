"""Assign each imported talk to the nearest topic using transcript embeddings."""

import csv
import math
import os
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
MODEL_NAME = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))

TOPIC_PROFILES = {
    "Technology": (
        "technology computers software internet artificial intelligence robotics "
        "digital systems engineering machines innovation"
    ),
    "Education": (
        "education teaching learning school university students teachers classroom "
        "knowledge curriculum literacy"
    ),
    "Environment": (
        "environment climate change conservation pollution sustainability nature "
        "energy ecosystems biodiversity oceans forests"
    ),
    "Health": (
        "health medicine disease treatment doctors patients biology public health "
        "nutrition disability healthcare"
    ),
    "Psychology": (
        "psychology mind brain emotions behavior happiness cognition memory mental "
        "health relationships human motivation"
    ),
    "Business": (
        "business economics finance markets entrepreneurship companies management "
        "leadership jobs investment productivity"
    ),
    "Science": (
        "science research physics chemistry mathematics astronomy experiments space "
        "scientific discovery evidence"
    ),
    "Society": (
        "society politics government justice inequality poverty community law war "
        "democracy human rights social change"
    ),
    "Culture": (
        "culture art music literature design creativity language history identity "
        "film architecture storytelling"
    ),
    "Personal development": (
        "personal development self improvement success habits courage resilience "
        "career goals confidence life lessons"
    ),
}


def parse_vector(value: str) -> np.ndarray:
    return np.fromstring(value.strip("[]"), sep=",", dtype=np.float32)


def normalize(vector: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


def main():
    model = TextEmbedding(model_name=MODEL_NAME, cache_dir=str(DATASET_ROOT / "models" / "fastembed"))
    topic_names = list(TOPIC_PROFILES)
    topic_vectors = np.vstack(
        list(model.embed([TOPIC_PROFILES[name] for name in topic_names]))
    )
    topic_vectors = np.vstack([normalize(vector) for vector in topic_vectors])

    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                SELECT a.id, a.external_id, a.title, s.embedding::text AS embedding
                FROM audio_files a
                JOIN transcript_segments s ON s.audio_id = a.id
                WHERE s.embedding IS NOT NULL
                ORDER BY a.id, s.segment_index
                """
            )
        ).mappings().all()

    talks = {}
    for row in rows:
        talk = talks.setdefault(
            row["id"],
            {
                "audio_id": row["id"],
                "external_id": row["external_id"],
                "title": row["title"],
                "vectors": [],
            },
        )
        talk["vectors"].append(normalize(parse_vector(row["embedding"])))

    raw_scores = []
    ordered_talks = list(talks.values())
    for talk in ordered_talks:
        segment_vectors = np.vstack(talk["vectors"])
        similarities = segment_vectors @ topic_vectors.T
        top_count = max(1, math.ceil(len(segment_vectors) * 0.2))
        top_scores = np.partition(similarities, -top_count, axis=0)[-top_count:]
        raw_scores.append(top_scores.mean(axis=0))

    raw_score_matrix = np.vstack(raw_scores)
    score_means = raw_score_matrix.mean(axis=0)
    score_deviations = raw_score_matrix.std(axis=0)
    normalized_scores = (raw_score_matrix - score_means) / np.where(
        score_deviations == 0, 1, score_deviations
    )

    assignments = []
    for index, (talk, scores) in enumerate(
        zip(ordered_talks, normalized_scores), 1
    ):
        ranking = np.argsort(scores)[::-1]
        best_index, second_index = int(ranking[0]), int(ranking[1])
        assignments.append(
            {
                "audio_id": talk["audio_id"],
                "external_id": talk["external_id"],
                "title": talk["title"],
                "topic": topic_names[best_index],
                "semantic_score": float(raw_score_matrix[index - 1, best_index]),
                "normalized_score": float(scores[best_index]),
                "second_topic": topic_names[second_index],
                "margin": float(scores[best_index] - scores[second_index]),
            }
        )
        if index % 50 == 0 or index == len(ordered_talks):
            print(f"Classified {index}/{len(ordered_talks)} talks", flush=True)

    with engine.begin() as connection:
        topic_ids = dict(
            connection.execute(text("SELECT name, id FROM topics")).all()
        )
        for assignment in assignments:
            connection.execute(
                text("UPDATE audio_files SET topic_id = :topic_id WHERE id = :audio_id"),
                {
                    "topic_id": topic_ids[assignment["topic"]],
                    "audio_id": assignment["audio_id"],
                },
            )

    report_path = DATASET_ROOT / "librispeech-long" / "topic_assignments.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=assignments[0].keys())
        writer.writeheader()
        writer.writerows(assignments)
    print(f"Saved audit report to {report_path}", flush=True)


if __name__ == "__main__":
    main()
