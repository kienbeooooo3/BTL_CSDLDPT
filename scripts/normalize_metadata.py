"""Normalize TED-LIUM identifiers and create a stratified topic review sheet."""

import csv
import os
import re
from pathlib import Path

from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))


def split_camel_case(value: str) -> str:
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    value = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_identifier(external_id: str):
    match = re.match(r"^(?P<speaker>.+?)_(?P<year>\d{4})(?P<suffix>[A-Z]*)$", external_id)
    if not match:
        speaker = split_camel_case(external_id.replace("_", " "))
        return speaker, speaker
    speaker = split_camel_case(match.group("speaker"))
    year = match.group("year")
    return speaker, f"{speaker} ({year})"


def main():
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        talks = connection.execute(
            text(
                """
                SELECT a.id, a.external_id, a.speaker_id
                FROM audio_files a
                ORDER BY a.id
                """
            )
        ).mappings().all()

    audit_rows = []
    with engine.begin() as connection:
        for talk in talks:
            speaker_name, title = parse_identifier(talk["external_id"])
            connection.execute(
                text("UPDATE speakers SET name = :name WHERE id = :speaker_id"),
                {"name": speaker_name, "speaker_id": talk["speaker_id"]},
            )
            connection.execute(
                text("UPDATE audio_files SET title = :title WHERE id = :audio_id"),
                {"title": title, "audio_id": talk["id"]},
            )
            audit_rows.append(
                {
                    "audio_id": talk["id"],
                    "external_id": talk["external_id"],
                    "speaker_name": speaker_name,
                    "display_title": title,
                }
            )

    metadata_dir = DATASET_ROOT / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    audit_path = metadata_dir / "normalized_metadata.csv"
    with audit_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=audit_rows[0].keys())
        writer.writeheader()
        writer.writerows(audit_rows)

    assignments_path = metadata_dir / "topic_assignments.csv"
    with assignments_path.open(encoding="utf-8") as source:
        assignments = list(csv.DictReader(source))
    assignments.sort(key=lambda row: float(row["margin"]))

    review_rows = []
    topic_counts = {}
    for assignment in assignments:
        topic = assignment["topic"]
        if topic_counts.get(topic, 0) >= 5:
            continue
        topic_counts[topic] = topic_counts.get(topic, 0) + 1
        review_rows.append(
            {
                "external_id": assignment["external_id"],
                "display_title": parse_identifier(assignment["external_id"])[1],
                "predicted_topic": topic,
                "second_topic": assignment["second_topic"],
                "margin": assignment["margin"],
                "manual_topic": "",
                "is_correct": "",
                "notes": "",
            }
        )
    review_rows.sort(key=lambda row: (row["predicted_topic"], float(row["margin"])))
    review_path = metadata_dir / "topic_manual_review.csv"
    with review_path.open("w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(output, fieldnames=review_rows[0].keys())
        writer.writeheader()
        writer.writerows(review_rows)

    print(f"Normalized {len(audit_rows)} talks")
    print(f"Saved metadata audit to {audit_path}")
    print(f"Saved {len(review_rows)} review rows to {review_path}")


if __name__ == "__main__":
    main()
