"""Evaluate the searchable LibriSpeech-Long collection with held-out audio."""

import argparse
import hashlib
import json
import math
import os
import statistics
import urllib.request
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", str(PROJECT_ROOT / "dataset")))
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search"
)
API_ROOT = os.getenv("API_ROOT", "http://localhost:8000").rstrip("/")
TOP_K = 3


def search_audio(path, audio_bytes):
    boundary = uuid4().hex
    header = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="diagnostics"\r\n\r\n'
        "true\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{API_ROOT}/api/search-audio",
        data=header + audio_bytes + f"\r\n--{boundary}--\r\n".encode("ascii"),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)


def count_matching_terms(connection, terms):
    return connection.execute(
        text(
            """
            SELECT count(*) FROM transcript_segments s
            JOIN collection_members m ON m.audio_id = s.audio_id
            WHERE s.transcript ILIKE ANY(CAST(:patterns AS text[]))
            """
        ),
        {"patterns": [f"%{term}%" for term in terms]},
    ).scalar_one()


def check_matches(case_name, matches, active, references):
    ids = [match["external_id"] for match in matches]
    scores = [match["score"] for match in matches]
    if len(ids) != TOP_K or len(set(ids)) != TOP_K or not set(ids) <= active.keys():
        raise ValueError(f"{case_name}: expected three distinct matches in the searchable collection")
    if not all(math.isfinite(score) for score in scores) or scores != sorted(scores, reverse=True):
        raise ValueError(f"{case_name}: scores must be finite and sorted in descending order")
    for match in matches:
        if match["topic"] != active[match["external_id"]]["topic"]:
            raise ValueError(f"{case_name}: result has a topic different from the active collection")

    ranks = [rank for rank, external_id in enumerate(ids, 1) if references is not None and external_id in references]
    metrics = None if references is None else {
        "hit_at_3": bool(ranks),
        "precision_at_3": len(ranks) / TOP_K,
        "reciprocal_rank_at_3": 1.0 / ranks[0] if ranks else 0.0,
    }
    return {
        "reference_ids": sorted(references) if references is not None else None,
        "metrics": metrics,
        "matches": [
            {**match, "reference_match": match["external_id"] in references if references is not None else None}
            for match in matches
        ],
    }


def evaluate_case(case, catalog, active, active_hashes, connection):
    case_name = case["id"]
    result = {"case_id": case_name, "group": case["group"], "subject": case["subject"]}
    external_id = case.get("external_id")
    if external_id:
        source = catalog[external_id]
        if external_id in active:
            raise ValueError(f"{case_name}: query WAV must be held out from the searchable collection")
        input_file = case.get("input_file")
        path = PROJECT_ROOT / input_file if input_file else DATASET_ROOT / source["relative_path"]
        content_refs = {
            key for key, item in active.items()
            if item["book_id"] == source["book_id"] and item["chapter_id"] == source["chapter_id"]
        }
        voice_refs = {
            key for key, item in active.items()
            if item["speaker_id"] == source["speaker_id"] and item["chapter_id"] != source["chapter_id"]
        }
        result.update(
            query_external_id=external_id,
            query_speaker=source["speaker"],
            query_chapter=source["chapter_title"],
            input_file=input_file or f"dataset/{source['relative_path']}",
        )
    else:
        source = None
        path = PROJECT_ROOT / case["input_file"]
        content_refs = voice_refs = None
        result.update(input_file=case["input_file"], query_speaker=case["speaker"])

    if case["group"] == "known":
        if not content_refs or not voice_refs:
            raise ValueError(f"{case_name}: expected content and cross-chapter speaker references")
    elif case["group"] == "novel":
        if source and any(item["book_id"] == source["book_id"] for item in active.values()):
            raise ValueError(f"{case_name}: novel archive query must come from an unpublished book")
        if count_matching_terms(connection, case["absent_terms"]):
            raise ValueError(f"{case_name}: at least one topic term exists in the searchable transcripts")
        content_refs = None
        voice_refs = voice_refs or None
        result.update(
            absent_terms=case["absent_terms"],
            reference_transcript=case.get("reference_transcript"),
        )
    else:
        raise ValueError(f"{case_name}: invalid group {case['group']!r}")

    audio_bytes = path.read_bytes()
    digest = hashlib.sha256(audio_bytes).hexdigest()
    if source and digest != source["sha256"]:
        raise ValueError(f"{case_name}: query WAV differs from the original source identified in the manifest")
    if digest in active_hashes:
        raise ValueError(f"{case_name}: query WAV duplicates the bytes of a searchable file")
    response = search_audio(path, audio_bytes)
    trace = response["diagnostics"]
    if trace["candidate_count"] != len(active):
        raise ValueError(f"{case_name}: the API used a different number of candidate files")
    if (trace["content_vector_dimensions"], trace["speaker_vector_dimensions"]) != (384, 192):
        raise ValueError(f"{case_name}: unexpected embedding dimensions")
    if len(trace["content_vector_preview"]) != 6 or len(trace["speaker_vector_preview"]) != 6:
        raise ValueError(f"{case_name}: expected six trace values for each embedding")
    return {
        **result,
        "elapsed_ms": response["elapsed_ms"],
        "transcript": response["transcript"],
        "content_embedding_norm": response["content_embedding_norm"],
        "speaker_embedding_norm": response["speaker_embedding_norm"],
        "diagnostics": trace,
        "content": check_matches(case_name, response["content_matches"], active, content_refs),
        "voice": check_matches(case_name, response["voice_matches"], active, voice_refs),
    }


def summarize(records, candidate_count):
    known = [record for record in records if record["group"] == "known"]
    summary = {
        "searchable_files": candidate_count,
        "known_cases": len(known),
        "novel_cases": len(records) - len(known),
        "novel_cases_with_voice_reference": sum(
            row["group"] == "novel" and row["voice"]["metrics"] is not None for row in records
        ),
        "top_k": TOP_K,
        "median_latency_ms": round(statistics.median(row["elapsed_ms"] for row in records), 2),
    }
    for branch in ("content", "voice"):
        measurements = [record[branch]["metrics"] for record in known]
        summary[branch] = {
            "hits": sum(row["hit_at_3"] for row in measurements),
            "hit_at_3": statistics.fmean(row["hit_at_3"] for row in measurements),
            "precision_at_3": statistics.fmean(row["precision_at_3"] for row in measurements),
            "mrr_at_3": statistics.fmean(row["reciprocal_rank_at_3"] for row in measurements),
        } if measurements else None
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=PROJECT_ROOT / "demo" / "evaluation_cases.json")
    parser.add_argument("--output", type=Path, default=DATASET_ROOT / "librispeech-long" / "audio_search_evaluation.json")
    parser.add_argument("--sample", type=int, help="Run at most this many cases in manifest order")
    args = parser.parse_args()
    if args.sample is not None and args.sample < 1:
        parser.error("--sample must be positive")
    cases = json.loads(args.cases.read_text(encoding="utf-8"))[:args.sample]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        parser.error("the manifest must contain distinct case IDs")
    if args.sample is not None and args.output == parser.get_default("output"):
        parser.error("specify --output for a subset run to protect the full evaluation")

    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                SELECT a.external_id, a.relative_path, a.sha256, a.book_id, a.chapter_id, a.chapter_title,
                       a.speaker_id, sp.name AS speaker, t.name AS topic, m.audio_id IS NOT NULL AS active
                FROM audio_files a
                LEFT JOIN speakers sp ON sp.id = a.speaker_id
                LEFT JOIN collection_members m ON m.audio_id = a.id
                LEFT JOIN topics t ON t.id = m.topic_id
                """
            )
        ).mappings()
        catalog = {row["external_id"]: row for row in rows}
        active = {key: row for key, row in catalog.items() if row["active"]}
        active_hashes = {row["sha256"] for row in active.values()}
        records = []
        for case in cases:
            print(f"Evaluating {case['id']}", flush=True)
            records.append(evaluate_case(case, catalog, active, active_hashes, connection))

    report = {
        "reference_rules": {
            "content": "Same book and chapter as the held-out query",
            "voice": "Same speaker as the held-out query, with a different chapter",
        },
        "summary": summarize(records, len(active)),
        "cases": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps(report["summary"], indent=2), flush=True)
    print(f"Report saved to {args.output}", flush=True)


if __name__ == "__main__":
    main()
