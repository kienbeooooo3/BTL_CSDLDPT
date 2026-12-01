"""Populate or check the two attribute sets for the published LibriSpeech-Long collection."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from math import isclose
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from scripts.content_attributes import (
    CONTENT_FIELDS, JSON_FIELDS, corpus_idf, extract_content, score_topics, term_frequency, tfidf_vector,
)
from scripts.voice_attributes import EXTRACTOR_VERSION, VOICE_FIELDS, extract_voice


ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", str(ROOT / "dataset")))
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
VOICE_SELECTION = """
    SELECT a.id, a.external_id, a.relative_path, a.sha256
    FROM collection_members m
    JOIN audio_files a ON a.id = m.audio_id
    LEFT JOIN audio_voice_attributes v ON v.audio_id = a.id
    WHERE NOT :pending_only
       OR v.source_sha256 IS DISTINCT FROM a.sha256
       OR v.extractor_version IS DISTINCT FROM :extractor_version
    ORDER BY a.id
"""
VOICE_UPSERT = text("""
    INSERT INTO audio_voice_attributes (audio_id, source_sha256, extractor_version, features)
    SELECT a.id, a.sha256, :extractor_version, CAST(:features AS jsonb)
    FROM audio_files a JOIN collection_members m ON m.audio_id = a.id
    WHERE a.id = :audio_id AND a.sha256 = :source_sha256
    ON CONFLICT (audio_id) DO UPDATE SET
        source_sha256 = EXCLUDED.source_sha256,
        extractor_version = EXCLUDED.extractor_version,
        features = EXCLUDED.features,
        extracted_at = NOW()
""")


def voice_for_file(path: Path, expected_sha256: str) -> dict:
    with path.open("rb") as audio:
        actual = hashlib.file_digest(audio, "sha256").hexdigest()
    if actual != expected_sha256:
        raise ValueError("WAV checksum differs from audio_files.sha256")
    return extract_voice(path)


def save_voice(engine, item, features: dict) -> None:
    with engine.begin() as connection:
        saved = connection.execute(VOICE_UPSERT, {
            "audio_id": item.id, "source_sha256": item.sha256, "extractor_version": EXTRACTOR_VERSION,
            "features": json.dumps(features, allow_nan=False),
        }).rowcount
        if saved != 1:
            raise ValueError("audio changed or left the collection during extraction")


def populate_voice(engine, workers: int, force: bool) -> int:
    with engine.connect() as connection:
        files = connection.execute(text(VOICE_SELECTION), {
            "extractor_version": EXTRACTOR_VERSION, "pending_only": not force,
        }).all()
    failures = 0
    if files:
        print(f"Extracting full-file voice attributes for {len(files)} WAVs", flush=True)
        with ProcessPoolExecutor(max_workers=workers) as executor:
            pending = {
                executor.submit(voice_for_file, DATASET_ROOT / item.relative_path, item.sha256): item
                for item in files
            }
            for index, future in enumerate(as_completed(pending), 1):
                item = pending[future]
                try:
                    save_voice(engine, item, future.result())
                except Exception as error:
                    failures += 1
                    print(f"Voice {item.external_id}: {error}", flush=True)
                if index % 25 == 0 or index == len(files):
                    print(f"Voice {index - failures}/{len(files)} saved ({failures} failed)", flush=True)
    else:
        print("Voice attributes already match the current WAVs and extractor version", flush=True)
    return failures


def content_upsert():
    columns = ", ".join(CONTENT_FIELDS)
    values = ", ".join(f"CAST(:{key} AS jsonb)" if key in JSON_FIELDS else f":{key}" for key in CONTENT_FIELDS)
    updates = ", ".join(f"{key} = EXCLUDED.{key}" for key in CONTENT_FIELDS)
    return text(f"""
        INSERT INTO audio_content_attributes (audio_id, {columns})
        VALUES (:audio_id, {values})
        ON CONFLICT (audio_id) DO UPDATE SET {updates}, extracted_at = NOW()
    """)


def populate_content(engine) -> None:
    # The same embeddings and topic profiles are used by collection curation.
    from app.config import EMBEDDING_MODEL
    from scripts.curate_librispeech_long import TOPIC_PROFILES, profile_vectors

    print("Loading BGE topic profiles", flush=True)
    profiles = profile_vectors()
    names = list(TOPIC_PROFILES)
    with engine.begin() as connection:
        # Publish IDF and every sparse document together against one stable collection.
        connection.execute(text("LOCK TABLE audio_files, transcript_segments IN SHARE MODE"))
        connection.execute(text("LOCK TABLE collection_members IN SHARE MODE"))
        connection.execute(text("LOCK TABLE audio_content_idf IN SHARE ROW EXCLUSIVE MODE"))
        files = connection.execute(text("""
            SELECT a.id, a.external_id, a.transcript_path, a.language,
                   t.name AS main_topic, evidence.transcript AS evidence
            FROM collection_members m
            JOIN audio_files a ON a.id = m.audio_id
            JOIN topics t ON t.id = m.topic_id
            LEFT JOIN transcript_segments evidence
              ON evidence.audio_id = a.id AND evidence.segment_index = m.evidence_chunk_index
            ORDER BY a.id
        """)).all()
        if not files:
            raise ValueError("the published collection is empty")
        segments = defaultdict(list)
        for audio_id, vector in connection.execute(text("""
            SELECT s.audio_id, s.embedding::text
            FROM transcript_segments s JOIN collection_members m ON m.audio_id = s.audio_id
            WHERE s.embedding IS NOT NULL
            ORDER BY s.audio_id, s.segment_index
        """)):
            segments[audio_id].append(vector)
        transcripts = [(DATASET_ROOT / item.transcript_path).read_text(encoding="utf-8").strip() for item in files]
        frequencies = [term_frequency(transcript) for transcript in transcripts]
        idf = corpus_idf(frequencies)
        if not idf:
            raise ValueError("the published collection has no indexable terms")
        rows = []
        for item, transcript, frequency in zip(files, transcripts, frequencies, strict=True):
            if not item.evidence or not segments[item.id] or item.main_topic not in TOPIC_PROFILES:
                raise ValueError(f"{item.external_id} has missing or inconsistent topic evidence")
            attributes = extract_content(
                transcript, item.language, item.main_topic, item.evidence,
                tfidf_vector(frequency, idf), frequency, score_topics(segments[item.id], profiles, names),
                EMBEDDING_MODEL,
            )
            rows.append({"audio_id": item.id, **{
                key: json.dumps(value, allow_nan=False) if key in JSON_FIELDS else value
                for key, value in attributes.items()
            }})
        connection.execute(text("DELETE FROM audio_content_idf"))
        connection.execute(text("INSERT INTO audio_content_idf (term, idf) VALUES (:term, :idf)"),
                           [{"term": term, "idf": weight} for term, weight in idf.items()])
        connection.execute(content_upsert(), rows)
        connection.execute(text("""
            DELETE FROM audio_content_attributes c
            USING audio_files a
            WHERE a.id = c.audio_id AND a.source_split IS DISTINCT FROM 'upload'
              AND NOT EXISTS (SELECT 1 FROM collection_members m WHERE m.audio_id = c.audio_id)
        """))
    print(f"Content saved for {len(rows)} WAVs with {len(idf)} IDF terms", flush=True)


def attribute_coverage(connection) -> dict:
    results = connection.execute(text("""
        SELECT a.sha256, a.language, t.name AS indexed_topic,
               v.source_sha256, v.extractor_version, v.features,
               c.transcript, c.word_count, c.sentence_count, c.char_count, c.language AS content_language,
               c.keywords, c.keyphrase_count, c.term_frequency, c.tfidf_vector,
               c.main_topic, c.topic_labels, c.topic_scores, c.topic_count, c.summary,
               c.semantic_category, c.semantic_keywords, c.person_entities, c.organization_entities,
               c.location_entities, c.time_entities, c.content_type,
               vector_dims(c.embedding_vector) AS dimensions
        FROM collection_members m
        JOIN audio_files a ON a.id = m.audio_id
        JOIN topics t ON t.id = m.topic_id
        LEFT JOIN audio_voice_attributes v ON v.audio_id = a.id
        LEFT JOIN audio_content_features c ON c.audio_id = a.id
    """)).all()
    idf = dict(connection.execute(text("SELECT term, idf FROM audio_content_idf")).all())
    voice_fields = set(VOICE_FIELDS)
    valid_voice = valid_content = 0
    frequencies = []
    measured = Counter()
    entities = Counter()
    for row in results:
        if (
            row.source_sha256 == row.sha256 and row.extractor_version == EXTRACTOR_VERSION
            and row.features and set(row.features) == voice_fields
            and row.features["n_cycles"] > 0 and 0 < row.features["voiced_ratio"] <= 1
            and row.features["f0_mean_hz"] is not None and 59 <= row.features["f0_mean_hz"] <= 401
        ):
            valid_voice += 1
            measured.update(key for key, value in row.features.items() if value is not None)
        if (
            row.transcript and row.char_count == len(row.transcript)
            and row.word_count == len(row.transcript.split()) and 0 < row.sentence_count <= row.word_count
            and row.content_language == row.language and row.dimensions == 384 and row.main_topic == row.indexed_topic
            and row.topic_labels and row.topic_labels[0] == row.main_topic
            and row.topic_count == len(row.topic_labels)
            and row.semantic_category in row.topic_scores and set(row.topic_labels) <= row.topic_scores.keys()
            and row.keyphrase_count == len(row.keywords) and set(row.keywords) <= row.tfidf_vector.keys()
            and row.tfidf_vector and row.tfidf_vector.keys() == row.term_frequency.keys()
            and row.tfidf_vector.keys() <= idf.keys()
            and all(isclose(row.tfidf_vector[key], weight, rel_tol=1e-9)
                    for key, weight in tfidf_vector(row.term_frequency, idf).items())
            and row.summary and row.content_type == "audiobook_excerpt"
            and all(isinstance(getattr(row, key), list) for key in (
                "semantic_keywords", "person_entities", "organization_entities", "location_entities", "time_entities",
            ))
        ):
            valid_content += 1
            frequencies.append(row.term_frequency)
            entities.update(key for key in (
                "person_entities", "organization_entities", "location_entities", "time_entities",
            ) if getattr(row, key))
    expected_idf = corpus_idf(frequencies)
    return {
        "collection_files": len(results), "content_files": valid_content, "voice_files": valid_voice,
        "idf_terms": len(idf), "voice_columns": len(VOICE_FIELDS),
        "idf_valid": idf.keys() == expected_idf.keys()
        and all(isclose(idf[term], weight, rel_tol=1e-9) for term, weight in expected_idf.items()),
        "voice_missing_values": {key: valid_voice - measured[key] for key in VOICE_FIELDS if measured[key] < valid_voice},
        "files_with_entities": dict(entities),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--content-only", action="store_true")
    mode.add_argument("--voice-only", action="store_true")
    mode.add_argument("--check", action="store_true", help="Read and validate the saved attributes")
    parser.add_argument("--force-voice", action="store_true", help="Recompute voice attributes for every WAV")
    parser.add_argument("--workers", type=int, default=4, help="Number of parallel audio workers")
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error("--workers must be between 1 and 16")
    engine = create_engine(DATABASE_URL)
    try:
        if not args.check:
            with engine.begin() as connection:
                connection.execute(text((ROOT / "database" / "attributes.sql").read_text(encoding="utf-8")))
                if not connection.scalar(text("SELECT EXISTS (SELECT 1 FROM collection_members)")):
                    raise ValueError("publish a collection before extracting attributes")
            if not args.voice_only:
                populate_content(engine)
            if not args.content_only and populate_voice(engine, args.workers, args.force_voice):
                raise SystemExit(1)
        if not (args.content_only or args.voice_only):
            with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
                coverage = attribute_coverage(connection)
            print(json.dumps(coverage, indent=2), flush=True)
            count = coverage["collection_files"]
            if (
                not count or coverage["content_files"] != count or coverage["voice_files"] != count
                or not coverage["idf_valid"]
            ):
                raise SystemExit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
