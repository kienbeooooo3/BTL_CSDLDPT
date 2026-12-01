"""End-to-end checks for the content-based audio search system."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))
API_ROOT = os.getenv("API_ROOT", "http://localhost:8000")

SOURCE_FILES = 960
MINIMUM_FILES = 500
SEARCH_CASES = ["family and home", "life at sea", "electric light"]


class TestReport:
    def __init__(self):
        self.checks = []

    def add(self, name, passed, actual=None, expected=None, severity="error"):
        status = "PASS" if passed else ("WARN" if severity == "warning" else "FAIL")
        self.checks.append(
            {
                "name": name,
                "status": status,
                "actual": actual,
                "expected": expected,
            }
        )
        print(f"[{status}] {name}: {actual}")

    @property
    def failed(self):
        return [check for check in self.checks if check["status"] == "FAIL"]

    @property
    def warnings(self):
        return [check for check in self.checks if check["status"] == "WARN"]


def fetch_json(path):
    started = time.perf_counter()
    with urllib.request.urlopen(f"{API_ROOT}{path}", timeout=120) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload, (time.perf_counter() - started) * 1000


def database_checks(report, engine, selection):
    with engine.connect() as connection:
        counts = connection.execute(text(
            """
            WITH active_chunks AS (
                SELECT s.* FROM transcript_segments s
                JOIN collection_members m ON m.audio_id = s.audio_id
            )
            SELECT
                (SELECT count(*) FROM audio_files WHERE source_split IS DISTINCT FROM 'upload') AS source_files,
                (SELECT count(*) FROM active_chunks) AS segments,
                (SELECT count(*) FROM active_chunks WHERE embedding IS NULL OR vector_dims(embedding) <> 384) AS invalid_chunks,
                (SELECT count(*) FROM active_chunks WHERE start_time IS NOT NULL OR end_time IS NOT NULL) AS timed_segments,
                count(*) AS files,
                count(DISTINCT a.speaker_id) AS speakers,
                count(*) FILTER (WHERE a.speaker_id IS NULL) AS missing_speakers,
                count(*) FILTER (
                    WHERE a.duration_seconds IS NULL OR a.duration_seconds < 120 OR a.duration_seconds > 240
                ) AS invalid_durations,
                count(*) FILTER (
                    WHERE a.format = 'wav' AND a.sample_rate = 16000 AND a.channels = 1 AND a.bits_per_sample = 16
                ) AS pcm_files,
                count(*) FILTER (WHERE evidence.id IS NULL) AS missing_evidence,
                count(*) FILTER (WHERE vector_dims(f.content_embedding) = 384) AS content_vectors,
                count(*) FILTER (
                    WHERE vector_dims(f.speaker_embedding) = 192 AND vector_dims(f.mfcc_mean) = 13
                      AND f.pitch_mean_hz IS NOT NULL AND f.pitch_std_hz IS NOT NULL
                      AND f.rms_energy IS NOT NULL AND f.spectral_centroid_hz IS NOT NULL
                      AND f.speaking_rate_wpm IS NOT NULL AND f.analyzed_seconds = 6
                ) AS voice_features
            FROM collection_members m
            JOIN audio_files a ON a.id = m.audio_id
            LEFT JOIN audio_features f ON f.audio_id = a.id
            LEFT JOIN transcript_segments evidence
              ON evidence.audio_id = m.audio_id AND evidence.segment_index = m.evidence_chunk_index
            """
        )).mappings().one()
        active = connection.execute(text(
            """
            SELECT a.external_id, t.name, m.evidence_chunk_index, a.relative_path, a.transcript_path
            FROM collection_members m JOIN audio_files a ON a.id = m.audio_id
            JOIN topics t ON t.id = m.topic_id
            """
        )).all()
        excluded_audio_id = connection.execute(text(
            """
            SELECT a.id FROM audio_files a
            LEFT JOIN collection_members m ON m.audio_id = a.id
            WHERE m.audio_id IS NULL AND a.duration_seconds < 120
              AND a.source_split IS DISTINCT FROM 'upload'
            ORDER BY a.duration_seconds LIMIT 1
            """
        )).scalar_one_or_none()

    report.add("Source audio files", counts["source_files"] == SOURCE_FILES, counts["source_files"], SOURCE_FILES)
    report.add("At least 500 searchable files", counts["files"] >= MINIMUM_FILES, counts["files"], f">={MINIMUM_FILES}")
    observed = {row.external_id: (row.name, row.evidence_chunk_index) for row in active}
    expected = {key: (row["topic"], row["evidence_chunk_index"]) for key, row in selection.items()}
    mismatch = len(observed.items() ^ expected.items())
    report.add("Searchable files match the selection report", mismatch == 0, mismatch, 0)
    report.add("Files missing speakers", counts["missing_speakers"] == 0, counts["missing_speakers"], 0)
    report.add("Transcript chunk count", counts["segments"] >= len(selection), counts["segments"], f">={len(selection)}")
    report.add("Text embeddings have 384 dimensions", counts["invalid_chunks"] == 0, counts["invalid_chunks"], 0)
    report.add("Transcript chunks without timestamps", counts["timed_segments"] == 0, counts["timed_segments"], 0)
    report.add("Selected durations are valid", counts["invalid_durations"] == 0, counts["invalid_durations"], 0)
    report.add("WAV PCM metadata covers searchable files", counts["pcm_files"] == len(selection), counts["pcm_files"], len(selection))
    report.add("Selected topics have transcript evidence", counts["missing_evidence"] == 0, counts["missing_evidence"], 0)
    report.add("Complete content vectors", counts["content_vectors"] == len(selection), counts["content_vectors"], len(selection))
    report.add("Complete speaker and acoustic features", counts["voice_features"] == len(selection), counts["voice_features"], len(selection))

    missing_paths = [
        path for row in active for path in (row.relative_path, row.transcript_path)
        if not path or not (DATASET_ROOT / path).is_file()
    ]
    report.add("All WAV and TXT paths exist", not missing_paths, len(missing_paths), 0)
    disk_wav_count = sum(1 for _ in (DATASET_ROOT / "librispeech-long").rglob("*.wav"))
    report.add("Source WAV archive count", disk_wav_count == SOURCE_FILES, disk_wav_count, SOURCE_FILES)
    return counts, excluded_audio_id


def api_checks(report, selection, counts, excluded_audio_id):
    health, health_ms = fetch_json("/health")
    report.add("Health endpoint", health.get("status") == "ok", health, {"status": "ok"})
    report.add("Health latency", health_ms < 1000, round(health_ms, 2), "<1000 ms", "warning")

    stats, _ = fetch_json("/api/stats")
    report.add("API audio file count", stats.get("files") == len(selection), stats.get("files"), len(selection))
    report.add("API distinct speaker count", stats.get("speakers") == counts["speakers"], stats.get("speakers"), counts["speakers"])
    topics, _ = fetch_json("/api/topics")
    expected_topics = {row["topic"] for row in selection.values()}
    report.add("Topics endpoint matches the collection", {row["name"] for row in topics} == expected_topics, len(topics), len(expected_topics))
    total = sum(item["file_count"] for item in topics)
    report.add("Topic API total", total == len(selection), total, len(selection))

    with urllib.request.urlopen(f"{API_ROOT}/", timeout=10) as response:
        homepage = response.read().decode("utf-8")
    report.add("Frontend loads", "search-form" in homepage, response.status, 200)

    queries_with_results = 0
    invalid_results = 0
    outside_collection = 0
    mode_latencies = {"keyword": [], "semantic": [], "hybrid": []}
    first_audio_id = None
    search_details = []
    for query in SEARCH_CASES:
        case = {"query": query, "modes": {}}
        for mode in mode_latencies:
            encoded = urllib.parse.urlencode({"q": query, "mode": mode, "limit": 5})
            results, latency = fetch_json(f"/api/search?{encoded}")
            mode_latencies[mode].append(latency)
            result_topics = [item.get("topic") for item in results]
            case["modes"][mode] = {
                "result_count": len(results),
                "topics": result_topics,
                "latency_ms": round(latency, 2),
            }
            queries_with_results += int(bool(results))
            invalid_results += sum(
                not item["transcript"].strip() or item["start_time"] is not None or item["end_time"] is not None
                for item in results
            )
            outside_collection += sum(item["external_id"] not in selection for item in results)
            if first_audio_id is None and results:
                first_audio_id = results[0]["audio_id"]
        search_details.append(case)

    expected_queries = len(SEARCH_CASES) * len(mode_latencies)
    report.add("Search queries return results", queries_with_results == expected_queries, queries_with_results, expected_queries)
    report.add("Search results contain untimed transcripts", invalid_results == 0, invalid_results, 0)
    report.add("Search results stay within the collection", outside_collection == 0, outside_collection, 0)
    topic = next((row for row in topics if row["name"] == "Work, craft and discovery"), None)
    filtered = []
    if topic:
        encoded = urllib.parse.urlencode({"q": "electric light", "mode": "semantic", "topic_id": topic["id"]})
        filtered, _ = fetch_json(f"/api/search?{encoded}")
    matching_topic = bool(filtered) and all(row["topic"] == topic["name"] for row in filtered)
    report.add("Search honors selected topic", matching_topic, len(filtered), ">0")
    for mode, latencies in mode_latencies.items():
        average = sum(latencies) / len(latencies)
        report.add(
            f"Average {mode} search latency",
            average < 3000,
            f"{average:.2f} ms",
            "<3000 ms",
            "warning",
        )

    if first_audio_id:
        request = urllib.request.Request(
            f"{API_ROOT}/api/audio/{first_audio_id}", headers={"Range": "bytes=0-1023"}
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            audio_bytes = response.read()
        report.add("Audio streaming supports byte ranges", response.status == 206, response.status, 206)
        is_wav = audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE"
        report.add("Audio endpoint returns WAV", is_wav, len(audio_bytes), "WAV header")
    else:
        report.add("Audio endpoint test", False, "No search result", "An audio ID")

    excluded_status = None
    if excluded_audio_id is not None:
        try:
            with urllib.request.urlopen(f"{API_ROOT}/api/audio/{excluded_audio_id}", timeout=20) as response:
                excluded_status = response.status
        except urllib.error.HTTPError as error:
            excluded_status = error.code
    report.add("Excluded WAV is outside public search playback", excluded_status == 404, excluded_status, 404)

    return search_details, mode_latencies


def main():
    report = TestReport()
    engine = create_engine(DATABASE_URL)
    collection = DATASET_ROOT / "librispeech-long"
    decisions = json.loads((collection / "curation.json").read_text(encoding="utf-8"))
    selection = {row["external_id"]: row for row in decisions if row["included"]}
    counts, excluded_audio_id = database_checks(report, engine, selection)
    search_details, latencies = api_checks(report, selection, counts, excluded_audio_id)

    output = {
        "summary": {
            "passed": sum(check["status"] == "PASS" for check in report.checks),
            "warnings": len(report.warnings),
            "failed": len(report.failed),
            "total": len(report.checks),
        },
        "checks": report.checks,
        "search_cases": search_details,
        "latencies_ms": latencies,
    }
    output_path = collection / "system_test_report.json"
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Report saved to {output_path}")
    print(json.dumps(output["summary"], indent=2))
    raise SystemExit(1 if report.failed else 0)


if __name__ == "__main__":
    main()
