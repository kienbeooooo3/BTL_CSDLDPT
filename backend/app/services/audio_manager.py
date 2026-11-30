"""Manage stored audio and coordinate feature extraction for Report 2."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import DATASET_ROOT
from ..db import SessionLocal
from ..schemas import (
    AudioAttributesResponse,
    ExtractionStatusResponse,
    IngestAudioResponse,
)
from .audio_index import extract_and_store
from .audio_upload import read_audio_metadata, staged_audio_upload


logger = logging.getLogger(__name__)
_status_lock = Lock()
_status = ExtractionStatusResponse(state="idle")


def _dataset_path(relative_path: str) -> Path:
    path = DATASET_ROOT / relative_path
    resolved = path.resolve()
    if DATASET_ROOT not in resolved.parents:
        raise HTTPException(409, "Stored path is outside the audio dataset")
    return path


def _checksum(path: Path) -> str:
    with path.open("rb") as audio:
        return hashlib.file_digest(audio, "sha256").hexdigest()


def _find_upload(db: Session, external_id: str) -> IngestAudioResponse | None:
    record = db.execute(
        text("SELECT id AS audio_id, external_id, relative_path FROM audio_files WHERE external_id = :external_id"),
        {"external_id": external_id},
    ).mappings().one_or_none()
    if record is None:
        return None
    if not _dataset_path(record["relative_path"]).is_file():
        raise HTTPException(409, "The previously uploaded audio file is unavailable")
    return IngestAudioResponse.model_validate(dict(record))


def _locked_audio(db: Session, audio_id: int):
    row = db.execute(
        text("""
            SELECT a.relative_path, a.transcript_path, a.sha256, a.language,
                   c.transcript, m.evidence_chunk_index
            FROM audio_files a
            LEFT JOIN audio_content_attributes c ON c.audio_id = a.id
            LEFT JOIN collection_members m ON m.audio_id = a.id
            WHERE a.id = :audio_id FOR UPDATE OF a
        """),
        {"audio_id": audio_id},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Audio not found")
    return row


def ingest_audio_file(
    file: UploadFile,
    db: Session,
    *,
    title: str | None = None,
    speaker_name: str | None = None,
    topic_id: int | None = None,
    transcript: str | None = None,
) -> IngestAudioResponse:
    """Index an upload separately from the curated search collection."""
    directory = _dataset_path("audio")
    directory.mkdir(exist_ok=True)
    with staged_audio_upload(file, directory) as staged:
        sha256 = _checksum(staged)
        external_id = f"upload-{sha256}"
        relative_path = f"audio/{external_id}-{uuid4().hex}{staged.suffix}"
        saved_path = None
        try:
            with db.begin():
                existing = _find_upload(db, external_id)
                if existing is not None:
                    return existing
                metadata = read_audio_metadata(staged)
                if topic_id is not None and not db.execute(
                    text("SELECT id FROM topics WHERE id = :id"), {"id": topic_id}
                ).scalar_one_or_none():
                    raise HTTPException(422, "Unknown topic_id")
                audio_id = db.execute(
                    text("""
                        INSERT INTO audio_files (
                            external_id, title, topic_id, relative_path, format, duration_seconds,
                            sample_rate, channels, bits_per_sample, file_size, sha256, source_split
                        ) VALUES (
                            :external_id, :title, :topic_id, :relative_path, :format, :duration_seconds,
                            :sample_rate, :channels, :bits_per_sample, :file_size, :sha256, 'upload'
                        )
                        ON CONFLICT (external_id) DO NOTHING RETURNING id
                    """),
                    {
                        **metadata, "external_id": external_id, "relative_path": relative_path,
                        "title": (title or "").strip() or Path(file.filename or "Audio").stem,
                        "topic_id": topic_id, "sha256": sha256,
                    },
                ).scalar_one_or_none()
                if audio_id is None:
                    existing = _find_upload(db, external_id)
                    if existing is None:
                        raise HTTPException(409, "The upload changed concurrently. Retry the request.")
                    return existing

                speaker = (speaker_name or "").strip()
                if speaker:
                    speaker_key = hashlib.sha256(speaker.casefold().encode()).hexdigest()
                    speaker_id = db.execute(
                        text("""
                            INSERT INTO speakers (external_id, name) VALUES (:external_id, :name)
                            ON CONFLICT (external_id) DO UPDATE SET name = speakers.name RETURNING id
                        """),
                        {"external_id": f"upload-{speaker_key}", "name": speaker},
                    ).scalar_one()
                    db.execute(
                        text("UPDATE audio_files SET speaker_id = :speaker_id WHERE id = :audio_id"),
                        {"speaker_id": speaker_id, "audio_id": audio_id},
                    )
                extract_and_store(db, audio_id, staged, sha256, transcript, "en")
                saved_path = staged.replace(_dataset_path(relative_path))
        except Exception:
            if saved_path is not None:
                saved_path.unlink(missing_ok=True)
            raise
    return IngestAudioResponse(audio_id=audio_id, external_id=external_id, relative_path=relative_path)


def get_audio_attributes(audio_id: int, db: Session) -> AudioAttributesResponse:
    """Read audio metadata even when one or both detailed attribute sets are missing."""
    row = db.execute(
        text("""
            SELECT a.id AS audio_id, a.external_id, a.title, sp.name AS speaker, t.name AS topic,
                   to_jsonb(v) - 'audio_id' AS voice_attributes,
                   CASE WHEN c.audio_id IS NOT NULL THEN (to_jsonb(c) - 'audio_id') ||
                       jsonb_build_object('embedding_vector', CAST(f.content_embedding AS real[]))
                   END AS content_attributes
            FROM audio_files a
            LEFT JOIN speakers sp ON sp.id = a.speaker_id
            LEFT JOIN collection_members m ON m.audio_id = a.id
            LEFT JOIN topics t ON t.id = coalesce(m.topic_id, a.topic_id)
            LEFT JOIN audio_voice_attributes v ON v.audio_id = a.id
            LEFT JOIN audio_content_attributes c ON c.audio_id = a.id
            LEFT JOIN audio_features f ON f.audio_id = a.id
            WHERE a.id = :audio_id
        """),
        {"audio_id": audio_id},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Audio not found")
    return AudioAttributesResponse.model_validate(dict(row))


def reextract_audio(audio_id: int, db: Session) -> AudioAttributesResponse:
    """Refresh both attribute sets while preserving an available source transcript."""
    with db.begin():
        audio = _locked_audio(db, audio_id)
        path = _dataset_path(audio["relative_path"])
        if not path.is_file():
            raise HTTPException(404, "Audio file unavailable")
        sha256 = _checksum(path)
        if audio["sha256"] and sha256 != audio["sha256"]:
            raise HTTPException(409, "Audio SHA-256 differs from the stored record")
        transcript = audio["transcript"]
        if audio["transcript_path"]:
            transcript_source = _dataset_path(audio["transcript_path"])
            if transcript_source.is_file():
                transcript = transcript_source.read_text(encoding="utf-8")
        if not audio["sha256"]:
            db.execute(
                text("UPDATE audio_files SET sha256 = :sha256 WHERE id = :audio_id"),
                {"sha256": sha256, "audio_id": audio_id},
            )
        extract_and_store(
            db, audio_id, path, sha256, transcript, audio["language"],
            evidence_chunk_index=audio["evidence_chunk_index"],
        )
        return get_audio_attributes(audio_id, db)


def begin_missing_extraction() -> bool:
    global _status
    with _status_lock:
        if _status.state == "running":
            return False
        _status = ExtractionStatusResponse(state="running")
        return True


def _record_status(**changes) -> None:
    global _status
    with _status_lock:
        _status = _status.model_copy(update=changes)


def extract_missing_attributes_task() -> None:
    """Extract missing rows for the indexed collection, committing each file separately."""
    try:
        with SessionLocal() as db:
            pending = db.execute(text("""
                SELECT m.audio_id FROM collection_members m
                LEFT JOIN audio_voice_attributes v ON v.audio_id = m.audio_id
                LEFT JOIN audio_content_attributes c ON c.audio_id = m.audio_id
                WHERE v.audio_id IS NULL OR c.audio_id IS NULL
                ORDER BY m.audio_id
            """)).scalars().all()
        failures = 0
        _record_status(total=len(pending))
        for index, audio_id in enumerate(pending, 1):
            try:
                with SessionLocal() as db:
                    reextract_audio(audio_id, db)
            except NotImplementedError:
                raise
            except Exception:
                failures += 1
                logger.exception("Could not extract attributes for audio_id=%s", audio_id)
            _record_status(processed=index)
        _record_status(
            state="failed" if failures else "completed",
            detail=f"{failures} file(s) failed extraction" if failures else None,
        )
    except NotImplementedError as exc:
        _record_status(state="failed", detail=str(exc))
    except Exception:
        logger.exception("Could not finish the missing-attributes job")
        _record_status(state="failed", detail="Background extraction failed")


def get_extraction_status() -> ExtractionStatusResponse:
    """Return a snapshot of the current worker's extraction status."""
    with _status_lock:
        return _status.model_copy()


def delete_audio_file(audio_id: int, db: Session, *, delete_disk_file: bool = False) -> dict:
    """Delete linked rows and optionally remove the stored audio file."""
    staged = None
    try:
        with db.begin():
            audio = _locked_audio(db, audio_id)
            if delete_disk_file:
                path = _dataset_path(audio["relative_path"])
                shared_path = db.execute(
                    text("SELECT 1 FROM audio_files WHERE relative_path = :path AND id <> :id LIMIT 1"),
                    {"path": audio["relative_path"], "id": audio_id},
                ).scalar_one_or_none()
                if shared_path:
                    raise HTTPException(409, "The file is shared by another audio record")
                if path.is_file():
                    staged = path.rename(path.with_name(f".{uuid4().hex}.deleted"))
            db.execute(text("DELETE FROM audio_files WHERE id = :id"), {"id": audio_id})
    except Exception:
        if staged is not None:
            staged.rename(path)
        raise

    file_deleted = False
    if staged is not None:
        try:
            staged.unlink()
            file_deleted = True
        except OSError:
            logger.exception("Database record deleted but an audio file remains at %s", staged)
    return {"audio_id": audio_id, "deleted": True, "file_deleted": file_deleted}
