"""Convert the official LibriSpeech-Long archive to WAV and build its manifest."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import wave
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


COLLECTION = "librispeech-long"
SOURCE_URL = "https://github.com/google-deepmind/librispeech-long"
SPLIT_COUNTS = {"dev-clean": 295, "dev-other": 188, "test-clean": 270, "test-other": 207}
METADATA_FILES = {"SPEAKERS.TXT", "CHAPTERS.TXT", "BOOKS.TXT"}
CLIP_NAME = re.compile(r"(\d+)_(\d+)\.(flac|txt)")


def parse_metadata(content):
    entries = ([field.strip() for field in row.split("|")] for row in content.splitlines())
    return {fields[0]: fields for fields in entries if fields[0].isdigit()}


def read_metadata(path):
    if path.is_dir():
        return {
            name: parse_metadata((path / name).read_text(encoding="utf-8-sig"))
            for name in METADATA_FILES
        }
    tables = {}
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            name = Path(member.name).name
            if not member.isfile() or name not in METADATA_FILES:
                continue
            tables[name] = parse_metadata(archive.extractfile(member).read().decode("utf-8-sig"))
            if METADATA_FILES == tables.keys():
                return tables
    raise ValueError(f"Missing original LibriSpeech metadata in {path}")


def extract_pairs(archive_path, raw_root):
    audio_files, transcripts = set(), set()
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            parts = member.name.removeprefix("./").split("/")
            if not member.isfile() or len(parts) != 5 or parts[0] != COLLECTION:
                continue
            _, split, speaker, chapter, filename = parts
            match = CLIP_NAME.fullmatch(filename)
            if split not in SPLIT_COUNTS or not speaker.isascii() or not speaker.isdigit():
                continue
            if match is None or match[1] != chapter:
                continue
            path = Path(split, speaker, chapter, filename)
            files = audio_files if match[3] == "flac" else transcripts
            key = path.with_suffix("")
            if key in files:
                raise ValueError(f"Duplicate archive entry: {member.name}")
            files.add(key)
            target = raw_root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
    if audio_files != transcripts:
        raise ValueError(f"Unpaired FLAC/TXT clips: {sorted(audio_files ^ transcripts)[:5]}")
    counts = Counter(path.parts[0] for path in audio_files)
    if counts != SPLIT_COUNTS:
        raise ValueError(f"Unexpected per-split clip counts: {dict(counts)}")
    return sorted(audio_files)


def prepare_clip(raw_root, dataset_root, clip, tables):
    split, speaker_id, chapter_id, name = clip.parts
    speaker = tables["SPEAKERS.TXT"][speaker_id]
    chapter = tables["CHAPTERS.TXT"][chapter_id]
    if speaker[2] != split or chapter[1] != speaker_id or chapter[3] != split:
        raise ValueError(f"Inconsistent speaker or chapter metadata for {clip}")
    book_id = chapter[5]
    book_title = tables["BOOKS.TXT"].get(book_id, (None, chapter[7]))[1]

    wav_relative = Path(COLLECTION) / clip.with_suffix(".wav")
    txt_relative = wav_relative.with_suffix(".txt")
    wav_path = dataset_root / wav_relative
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    txt_source = raw_root / clip.with_suffix(".txt")
    if not txt_source.read_text(encoding="utf-8").strip():
        raise ValueError(f"Empty transcript: {txt_source}")

    with tempfile.NamedTemporaryFile(dir=wav_path.parent, suffix=".wav.tmp", delete=False) as temporary:
        temp_wav = Path(temporary.name)
    try:
        subprocess.run(
            [
                "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(raw_root / clip.with_suffix(".flac")),
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", "-f", "wav", str(temp_wav),
            ],
            check=True,
        )
        with wave.open(str(temp_wav), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
            if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (16000, 1, 2):
                raise ValueError(f"Unexpected WAV parameters for {clip}")
            if not 0 < duration <= 240:
                raise ValueError(f"Unexpected duration {duration} for {clip}")
        with temp_wav.open("rb") as handle:
            sha256 = hashlib.file_digest(handle, "sha256").hexdigest()
        temp_wav.replace(wav_path)
    finally:
        temp_wav.unlink(missing_ok=True)
    shutil.copyfile(txt_source, dataset_root / txt_relative)

    return {
        "external_id": f"{speaker_id}-{chapter_id}-{name.split('_')[-1]}",
        "split": split,
        "speaker_id": speaker_id,
        "speaker_name": speaker[4],
        "speaker_gender": speaker[1],
        "chapter_id": chapter_id,
        "chapter_title": chapter[6],
        "book_id": book_id,
        "book_title": book_title,
        "audio_path": wav_relative.as_posix(),
        "transcript_path": txt_relative.as_posix(),
        "duration_seconds": duration,
        "sample_rate": 16000,
        "channels": 1,
        "bits_per_sample": 16,
        "file_size": wav_path.stat().st_size,
        "sha256": sha256,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Official LibriSpeech-Long v0.1 archive")
    parser.add_argument("metadata_source", type=Path, help="Original LibriSpeech dev-clean archive or extracted metadata directory")
    parser.add_argument("--dataset-root", type=Path, default=Path("dataset"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    tables = read_metadata(args.metadata_source)
    raw_root = args.archive.parent / COLLECTION
    clips = extract_pairs(args.archive, raw_root)
    print(f"Found {len(clips)} FLAC/TXT pairs. Converting to WAV.", flush=True)
    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = [pool.submit(prepare_clip, raw_root, args.dataset_root, clip, tables) for clip in clips]
        for future in tasks:
            rows.append(future.result())
            if len(rows) % 100 == 0:
                print(f"Prepared {len(rows)}/{len(clips)} clips", flush=True)

    manifest = args.dataset_root / COLLECTION / "manifest.json"
    temporary_manifest = manifest.with_suffix(".json.tmp")
    temporary_manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary_manifest.replace(manifest)
    print(f"Prepared {len(rows)} clips in {manifest.parent}", flush=True)


if __name__ == "__main__":
    main()
