import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import DATASET_ROOT, DEMO_ROOT
from .db import get_db
from .embedding import encode
from .routers.management import router as management_router

app = FastAPI(title="Content-based Audio Search", version="0.3.0")
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(management_router)

TRANSCRIPT_MARKERS = re.compile(r"<[^>]+>|\{[^}]+\}")
SEGMENT_ID = re.compile(r"\s*\([^()]*-F\d+_[MF]-S\d+\)\s*$", re.IGNORECASE)
ANNOTATION_COUNT = re.compile(r"\b([A-Za-z]+)\(\d+\)")


def clean_transcript(value: str) -> str:
    """Remove TED-LIUM scoring annotations while preserving spoken words."""
    value = TRANSCRIPT_MARKERS.sub(" ", value)
    value = SEGMENT_ID.sub("", value)
    value = ANNOTATION_COUNT.sub(r"\1", value)
    return re.sub(r"\s+", " ", value).strip()


def keyword_query(value: str) -> str:
    """Build a safe OR query so natural-language searches need not match every word."""
    words = re.findall(r"\w+", value.lower(), flags=re.UNICODE)
    return " | ".join(dict.fromkeys(words))


@app.get("/", include_in_schema=False)
def home():
    return FileResponse("static/index.html")


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    row = db.execute(
        text(
            "SELECT count(*) files, count(DISTINCT speaker_id) speakers, "
            "coalesce(sum(duration_seconds),0) seconds "
            "FROM collection_members m JOIN audio_files a ON a.id = m.audio_id"
        )
    ).mappings().one()
    return {
        **dict(row),
        "segments": db.execute(text(
            "SELECT count(*) FROM transcript_segments s JOIN collection_members m ON m.audio_id = s.audio_id"
        )).scalar_one(),
    }


@app.get("/api/topics")
def topics(db: Session = Depends(get_db)):
    return db.execute(
        text(
            "SELECT t.id, t.name, count(*) file_count "
            "FROM topics t JOIN collection_members m ON m.topic_id = t.id "
            "GROUP BY t.id, t.name ORDER BY t.name"
        )
    ).mappings().all()


@app.get("/api/search")
def search(
    q: str = Query(min_length=2, max_length=500),
    mode: str = Query("hybrid", pattern="^(keyword|semantic|hybrid)$"),
    topic_id: int | None = None,
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    vector = encode(q) if mode in {"semantic", "hybrid"} else None
    tsquery = keyword_query(q)
    sql = text(
        """
        WITH scored AS (
          SELECT s.*, m.topic_id,
            CASE WHEN :mode IN ('keyword','hybrid')
                 THEN ts_rank_cd(s.search_vector, to_tsquery('english', :tsquery))
                 ELSE 0 END AS keyword_score,
            CASE WHEN :mode IN ('semantic','hybrid') AND s.embedding IS NOT NULL
                 THEN 1 - (s.embedding <=> CAST(:embedding AS vector))
                 ELSE 0 END AS semantic_score
          FROM transcript_segments s
          JOIN collection_members m ON m.audio_id = s.audio_id
          WHERE (CAST(:topic_id AS bigint) IS NULL OR m.topic_id = CAST(:topic_id AS bigint))
        ),
        normalized AS (
          SELECT scored.*,
            keyword_score / NULLIF(max(keyword_score) OVER (), 0) AS normalized_keyword_score
          FROM scored
        )
        SELECT
          sc.id,
          a.id AS audio_id, a.external_id, a.title, a.duration_seconds,
          sp.name AS speaker, t.name AS topic,
          sc.start_time, sc.end_time, sc.transcript,
          CASE :mode
            WHEN 'keyword' THEN sc.keyword_score
            WHEN 'semantic' THEN sc.semantic_score
            ELSE 0.05 * coalesce(sc.normalized_keyword_score, 0) + 0.95 * sc.semantic_score
          END AS score
        FROM normalized sc
        JOIN audio_files a ON a.id = sc.audio_id
        LEFT JOIN speakers sp ON sp.id = a.speaker_id
        JOIN topics t ON t.id = sc.topic_id
        WHERE (:mode <> 'keyword' OR sc.keyword_score > 0)
        ORDER BY score DESC
        LIMIT :limit
        """
    )
    rows = db.execute(
        sql,
        {
            "q": q,
            "tsquery": tsquery,
            "mode": mode,
            "topic_id": topic_id,
            "embedding": str(vector) if vector else None,
            "limit": limit,
        },
    ).mappings().all()
    return [{**dict(row), "transcript": clean_transcript(row["transcript"])} for row in rows]


@app.get("/api/audio/{audio_id}")
def audio(audio_id: int, db: Session = Depends(get_db)):
    rel = db.execute(
        text(
            "SELECT a.relative_path FROM audio_files a "
            "JOIN collection_members m ON m.audio_id = a.id WHERE a.id = :id"
        ),
        {"id": audio_id},
    ).scalar_one_or_none()
    if not rel:
        raise HTTPException(404, "Audio not found")
    path = (DATASET_ROOT / rel).resolve()
    if DATASET_ROOT not in path.parents or not path.is_file():
        raise HTTPException(404, "Audio file unavailable")
    return FileResponse(path)


# ---------------------------------------------------------------------------
# Audio-to-Audio search (required by the assignment: 3 files most similar in
# content + 3 files most similar in voice, sorted by decreasing similarity).
# ---------------------------------------------------------------------------

ALLOWED_AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".sph"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB safety cap
DEMO_AUDIO_FILES = {"camille-known.wav", "salt-pile-novel.wav"}


@app.get("/api/demo-audio/{filename}", include_in_schema=False)
def demo_audio(filename: str):
    if filename not in DEMO_AUDIO_FILES:
        raise HTTPException(404, "Demo audio not found")
    path = DEMO_ROOT / filename
    if not path.is_file():
        raise HTTPException(404, "Demo audio unavailable")
    return FileResponse(path, media_type="audio/wav")


def _serialize_match(matches):
    """Convert numpy types to plain Python for JSON serialization."""
    out = []
    for item in matches or []:
        out.append(
            {
                "audio_id": item.get("audio_id"),
                "external_id": item.get("external_id"),
                "title": item.get("title"),
                "speaker": item.get("speaker"),
                "topic": item.get("topic"),
                "duration_seconds": item.get("duration_seconds"),
                "score": item.get("score"),
            }
        )
    return out


@app.post("/api/search-audio")
def search_audio(file: UploadFile = File(...), diagnostics: bool = Form(False)):
    """Upload an audio file and receive the 3 closest matches by content and voice."""
    # Local import keeps Whisper/ECAPA models cold-loaded at module level.
    from .infer import infer_file

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_AUDIO_EXT:
        raise HTTPException(
            400,
            f"Unsupported audio format {suffix!r}. Allowed: {sorted(ALLOWED_AUDIO_EXT)}",
        )

    tmp_path = None
    started = time.perf_counter()
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            shutil.copyfileobj(file.file, tmp)
            tmp_path = Path(tmp.name)
            size = tmp_path.stat().st_size
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File too large ({size} bytes > {MAX_UPLOAD_BYTES})")
        if size == 0:
            raise HTTPException(400, "Empty file")

        result = infer_file(tmp_path, include_diagnostics=diagnostics)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

        payload = {
            "input_filename": file.filename,
            "input_size_bytes": size,
            "elapsed_ms": elapsed_ms,
            "transcript": result.get("transcript", ""),
            "content_embedding_norm": result.get("content_embedding_norm"),
            "speaker_embedding_norm": result.get("speaker_embedding_norm"),
            "content_matches": _serialize_match(result.get("content_matches", [])),
            "voice_matches": _serialize_match(result.get("speaker_matches", [])),
        }
        if diagnostics:
            payload["diagnostics"] = result["diagnostics"]
        return JSONResponse(payload)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Audio search failed: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
