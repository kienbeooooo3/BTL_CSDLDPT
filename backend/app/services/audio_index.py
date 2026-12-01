"""Extract and persist the two attribute sets in the caller's transaction."""

import json
from math import isfinite
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import EMBEDDING_MODEL
from ..content import extractor as content_extractor
from ..embedding import transcript_chunks
from ..voice import extractor as voice_extractor


CONTENT_COLUMNS = (
    "transcript", "word_count", "sentence_count", "char_count", "language",
    "keywords", "term_frequency", "tfidf_vector", "keyphrase_count",
    "main_topic", "topic_labels", "topic_scores", "topic_count",
    "semantic_category", "semantic_keywords",
    "person_entities", "organization_entities", "location_entities", "time_entities",
    "summary", "content_type", "embedding_model",
)
_columns = ", ".join(CONTENT_COLUMNS)
_updates = ", ".join(f"{column} = EXCLUDED.{column}" for column in CONTENT_COLUMNS)
CONTENT_UPSERT = text(f"""
    INSERT INTO audio_content_attributes (audio_id, {_columns})
    SELECT :audio_id, {_columns}
    FROM jsonb_populate_record(NULL::audio_content_attributes, CAST(:attributes AS jsonb))
    ON CONFLICT (audio_id) DO UPDATE SET {_updates}, extracted_at = NOW()
""")


def _content_vector(transcript: str) -> str:
    vector = [float(value) for value in content_extractor.build_content_embedding(transcript)]
    if len(vector) != 384 or not all(isfinite(value) for value in vector) or not any(vector):
        raise ValueError("Content extractor must return a finite, nonzero 384-dimensional embedding")
    return json.dumps(vector, allow_nan=False)


def _voice_vector(db: Session, features: dict) -> list[float] | None:
    rows = db.execute(
        text("""
            SELECT feature_names, stats FROM voice_index_stats
            WHERE extractor_version = :version AND sample_count = (SELECT count(*) FROM collection_members)
        """),
        {"version": voice_extractor.EXTRACTOR_VERSION},
    ).mappings().all()
    if not rows:
        return None
    if len(rows) > 1:
        raise HTTPException(409, "More than one voice normalization set matches the current index")

    names = rows[0]["feature_names"]
    ordered_stats = {name: rows[0]["stats"][name] for name in names}
    vector = [float(value) for value in voice_extractor.build_voice_vector(features, ordered_stats)]
    if not vector or len(vector) != len(names) or not all(-3 <= value <= 3 for value in vector):
        raise ValueError("Voice vector must match the saved feature order and z-score limits")
    return vector


def extract_and_store(
    db: Session,
    audio_id: int,
    path: Path,
    sha256: str,
    transcript: str | None,
    language: str,
    *,
    evidence_chunk_index: int | None = None,
) -> None:
    if not transcript or not transcript.strip():
        recognized = content_extractor.transcribe_audio(path)
        transcript = recognized["transcript"]
        language = recognized.get("language") or language
    transcript = transcript.strip()
    chunks = transcript_chunks(transcript)
    if not chunks:
        raise HTTPException(422, "A nonempty transcript is required for indexing")
    if evidence_chunk_index is not None and evidence_chunk_index >= len(chunks):
        raise HTTPException(409, "The transcript no longer contains the collection's evidence segment")

    voice_features = voice_extractor.extract_voice_attributes(path)
    voice_vector = _voice_vector(db, voice_features)
    corpus_idf = dict(db.execute(text("SELECT term, idf FROM audio_content_idf")).all())
    content = content_extractor.extract_content_attributes(transcript, corpus_idf)
    content = {**content, "transcript": transcript, "language": language}
    content.setdefault("embedding_model", EMBEDDING_MODEL)
    embedding = _content_vector(transcript)
    segment_embeddings = [embedding] if len(chunks) == 1 else [_content_vector(chunk) for chunk in chunks]

    db.execute(
        text("UPDATE audio_files SET language = :language, summary = :summary WHERE id = :audio_id"),
        {"audio_id": audio_id, "language": language, "summary": content["summary"]},
    )
    db.execute(
        text("""
            INSERT INTO audio_features (audio_id, content_embedding)
            VALUES (:audio_id, CAST(:embedding AS vector))
            ON CONFLICT (audio_id) DO UPDATE SET content_embedding = EXCLUDED.content_embedding
        """),
        {"audio_id": audio_id, "embedding": embedding},
    )
    db.execute(
        text("""
            INSERT INTO transcript_segments (audio_id, segment_index, transcript, embedding)
            VALUES (:audio_id, :segment_index, :transcript, CAST(:embedding AS vector))
            ON CONFLICT (audio_id, segment_index) DO UPDATE SET
                start_time = CASE WHEN transcript_segments.transcript = EXCLUDED.transcript
                                  THEN transcript_segments.start_time END,
                end_time = CASE WHEN transcript_segments.transcript = EXCLUDED.transcript
                                THEN transcript_segments.end_time END,
                transcript = EXCLUDED.transcript, embedding = EXCLUDED.embedding
        """),
        [
            {"audio_id": audio_id, "segment_index": index, "transcript": chunk, "embedding": vector}
            for index, (chunk, vector) in enumerate(zip(chunks, segment_embeddings, strict=True))
        ],
    )
    db.execute(
        text("DELETE FROM transcript_segments WHERE audio_id = :audio_id AND segment_index >= :length"),
        {"audio_id": audio_id, "length": len(chunks)},
    )
    db.execute(
        text("""
            INSERT INTO audio_voice_attributes (audio_id, source_sha256, extractor_version, features, zscore_vector)
            VALUES (:audio_id, :sha256, :version, CAST(:features AS jsonb), CAST(:vector AS double precision[]))
            ON CONFLICT (audio_id) DO UPDATE SET
                source_sha256 = EXCLUDED.source_sha256, extractor_version = EXCLUDED.extractor_version,
                features = EXCLUDED.features, zscore_vector = EXCLUDED.zscore_vector, extracted_at = NOW()
        """),
        {
            "audio_id": audio_id, "sha256": sha256, "version": voice_extractor.EXTRACTOR_VERSION,
            "features": json.dumps(voice_features, allow_nan=False), "vector": voice_vector,
        },
    )
    db.execute(CONTENT_UPSERT, {"audio_id": audio_id, "attributes": json.dumps(content, allow_nan=False)})
