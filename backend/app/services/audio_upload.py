"""Stage bounded uploads and read their audio metadata before indexing."""

import json
import subprocess
import tempfile
from contextlib import contextmanager
from math import isfinite
from pathlib import Path

from fastapi import HTTPException, UploadFile

from ..config import ALLOWED_AUDIO_EXT, MAX_UPLOAD_BYTES


@contextmanager
def staged_audio_upload(file: UploadFile, directory: Path | None = None):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_AUDIO_EXT:
        raise HTTPException(400, f"Unsupported audio format. Allowed: {sorted(ALLOWED_AUDIO_EXT)}")

    path = None
    size = 0
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=directory) as temporary:
            path = Path(temporary.name)
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, f"Audio exceeds the {MAX_UPLOAD_BYTES}-byte limit")
                temporary.write(chunk)
        if not size:
            raise HTTPException(400, "Empty file")
        yield path
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def read_audio_metadata(path: Path) -> dict:
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "a:0",
                "-show_entries", "stream=sample_rate,channels,bits_per_sample,duration:format=duration",
                "-of", "json", str(path),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        info = json.loads(probe.stdout)
        stream = info["streams"][0]
        duration = float(info.get("format", {}).get("duration") or stream["duration"])
        sample_rate = int(stream["sample_rate"])
        channels = int(stream["channels"])
        if not isfinite(duration) or duration <= 0 or sample_rate <= 0 or channels <= 0:
            raise ValueError("Invalid audio metadata")
        return {
            "format": path.suffix[1:],
            "duration_seconds": duration,
            "sample_rate": sample_rate,
            "channels": channels,
            "bits_per_sample": int(stream.get("bits_per_sample") or 0) or None,
            "file_size": path.stat().st_size,
        }
    except FileNotFoundError as exc:
        raise HTTPException(503, "ffprobe is unavailable") from exc
    except (subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(400, "Invalid or unreadable audio") from exc
