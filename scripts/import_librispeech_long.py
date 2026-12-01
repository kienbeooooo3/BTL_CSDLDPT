"""Index the prepared LibriSpeech-Long WAV/TXT collection in PostgreSQL."""

import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from app.embedding import get_model, transcript_chunks
from scripts.prepare_librispeech_long import COLLECTION, SOURCE_URL, SPLIT_COUNTS


DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search"
)
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))


def main():
    manifest = DATASET_ROOT / COLLECTION / "manifest.json"
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    if len(rows) != sum(SPLIT_COUNTS.values()) or len({row["external_id"] for row in rows}) != len(rows):
        raise ValueError(f"Unexpected LibriSpeech-Long manifest: {manifest}")

    chunks_by_clip = []
    for clip in rows:
        if not (DATASET_ROOT / clip["audio_path"]).is_file():
            raise FileNotFoundError(clip["audio_path"])
        transcript = (DATASET_ROOT / clip["transcript_path"]).read_text(encoding="utf-8")
        chunks = transcript_chunks(transcript)
        if not chunks:
            raise ValueError(f"Empty transcript for {clip['external_id']}")
        chunks_by_clip.append(chunks)

    documents = [chunk for chunks in chunks_by_clip for chunk in chunks]
    print(f"Embedding {len(documents)} transcript chunks from {len(rows)} clips", flush=True)
    vectors = []
    for index, vector in enumerate(get_model().embed(documents, batch_size=32), 1):
        vectors.append(vector)
        if index % 500 == 0:
            print(f"Embedded {index}/{len(documents)} transcript chunks", flush=True)
    embeddings = iter(vectors)

    engine = create_engine(DATABASE_URL)
    with engine.begin() as db:
        db.execute(text("LOCK TABLE audio_files IN SHARE ROW EXCLUSIVE MODE"))
        existing_sources = db.execute(text(
            "SELECT DISTINCT source_url FROM audio_files WHERE source_split IS DISTINCT FROM 'upload'"
        )).scalars().all()
        if any(source != SOURCE_URL for source in existing_sources):
            raise ValueError("Use the PostgreSQL volume dedicated to LibriSpeech-Long.")

        for index, (clip, chunks) in enumerate(zip(rows, chunks_by_clip, strict=True), 1):
            speaker = db.execute(
                text(
                    """
                    INSERT INTO speakers (external_id, name, gender)
                    VALUES (:speaker_id, :speaker_name, :speaker_gender)
                    ON CONFLICT (external_id) DO UPDATE SET name = EXCLUDED.name, gender = EXCLUDED.gender
                    RETURNING id
                    """
                ),
                clip,
            ).scalar_one()
            audio_id = db.execute(
                text(
                    """
                    INSERT INTO audio_files (
                        external_id, title, speaker_id, relative_path, source_url, license, language,
                        format, duration_seconds, sample_rate, channels, bits_per_sample, file_size,
                        sha256, source_split, chapter_id, chapter_title, book_id, book_title, transcript_path
                    ) VALUES (
                        :external_id, :title, :speaker, :audio_path, :source, 'CC BY 4.0', 'en',
                        'wav', :duration_seconds, :sample_rate, :channels, :bits_per_sample, :file_size,
                        :sha256, :split, :chapter_id, :chapter_title, :book_id, :book_title, :transcript_path
                    )
                    ON CONFLICT (external_id) DO UPDATE SET
                        title = EXCLUDED.title, speaker_id = EXCLUDED.speaker_id,
                        relative_path = EXCLUDED.relative_path, duration_seconds = EXCLUDED.duration_seconds,
                        file_size = EXCLUDED.file_size, sha256 = EXCLUDED.sha256,
                        chapter_title = EXCLUDED.chapter_title, book_title = EXCLUDED.book_title,
                        transcript_path = EXCLUDED.transcript_path
                    RETURNING id
                    """
                ),
                {
                    **clip,
                    "speaker": speaker,
                    "source": SOURCE_URL,
                    "title": f"{clip['book_title']} · {clip['chapter_title']} ({clip['external_id']})",
                },
            ).scalar_one()
            db.execute(text("DELETE FROM transcript_segments WHERE audio_id = :id"), {"id": audio_id})
            db.execute(
                text(
                    """
                    INSERT INTO transcript_segments (audio_id, segment_index, transcript, embedding)
                    VALUES (:audio_id, :segment_index, :transcript, CAST(:embedding AS vector))
                    """
                ),
                [
                    {
                        "audio_id": audio_id,
                        "segment_index": segment_index,
                        "transcript": transcript,
                        "embedding": str(next(embeddings).tolist()),
                    }
                    for segment_index, transcript in enumerate(chunks)
                ],
            )
            db.execute(
                text(
                    """
                    INSERT INTO audio_features (audio_id, content_embedding)
                    SELECT :id, l2_normalize(avg(embedding))
                    FROM transcript_segments WHERE audio_id = :id
                    ON CONFLICT (audio_id) DO UPDATE SET content_embedding = EXCLUDED.content_embedding
                    """
                ),
                {"id": audio_id},
            )
            if index % 100 == 0:
                print(f"Indexed {index}/{len(rows)} clips", flush=True)
    print(f"Imported {len(rows)} LibriSpeech-Long clips", flush=True)


if __name__ == "__main__":
    main()
