"""Evaluate keyword, semantic and hybrid retrieval using topic-based relevance."""

import csv
import json
import os
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

API_ROOT = os.getenv("API_ROOT", "http://localhost:8000")
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))
QUERIES_PATH = DATASET_ROOT / "metadata" / "search_queries.csv"
JUDGMENTS_PATH = DATASET_ROOT / "metadata" / "search_judgments.csv"
REPORT_PATH = DATASET_ROOT / "metadata" / "search_evaluation_report.json"
MODES = ("keyword", "semantic", "hybrid")


def search(query, mode, limit=10):
    params = urllib.parse.urlencode({"q": query, "mode": mode, "limit": limit})
    started = time.perf_counter()
    with urllib.request.urlopen(f"{API_ROOT}/api/search?{params}", timeout=120) as response:
        results = json.loads(response.read().decode("utf-8"))
    return results, (time.perf_counter() - started) * 1000


def metrics(rows, query_ids, query_latencies):
    by_query = defaultdict(list)
    for row in rows:
        by_query[row["query_id"]].append(row)

    p5_values, p10_values, reciprocal_ranks = [], [], []
    for query_id in query_ids:
        results = by_query.get(query_id, [])
        results.sort(key=lambda row: int(row["rank"]))
        relevance = [int(row["relevant"]) for row in results]
        p5_values.append(sum(relevance[:5]) / 5)
        p10_values.append(sum(relevance[:10]) / 10)
        first_relevant = next((index for index, value in enumerate(relevance, 1) if value), None)
        reciprocal_ranks.append(1 / first_relevant if first_relevant else 0)

    count = len(query_ids)
    return {
        "query_count": count,
        "zero_result_queries": sum(not by_query.get(query_id) for query_id in query_ids),
        "precision_at_5": sum(p5_values) / count,
        "precision_at_10": sum(p10_values) / count,
        "mrr": sum(reciprocal_ranks) / count,
        "average_latency_ms": sum(query_latencies.values()) / count,
    }


def main():
    with QUERIES_PATH.open(encoding="utf-8-sig") as source:
        queries = list(csv.DictReader(source))

    judgments = []
    latencies_by_mode = {mode: {} for mode in MODES}
    for number, item in enumerate(queries, 1):
        for mode in MODES:
            results, latency = search(item["query"], mode, 10)
            latencies_by_mode[mode][item["query_id"]] = latency
            for rank, result in enumerate(results, 1):
                judgments.append(
                    {
                        "query_id": item["query_id"],
                        "query": item["query"],
                        "expected_topic": item["expected_topic"],
                        "mode": mode,
                        "rank": rank,
                        "audio_id": result["audio_id"],
                        "title": result["title"],
                        "result_topic": result.get("topic") or "",
                        "score": result["score"],
                        "relevant": "1" if result.get("topic") == item["expected_topic"] else "0",
                        "latency_ms": f"{latency:.2f}",
                    }
                )
        print(f"Evaluated {number}/{len(queries)} queries", flush=True)

    with JUDGMENTS_PATH.open("w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(output, fieldnames=judgments[0].keys())
        writer.writeheader()
        writer.writerows(judgments)

    report = {
        "evaluation_type": "topic-based proxy relevance",
        "relevance_rule": "A result is relevant when its reviewed database topic equals the query's expected topic.",
        "limitations": "This is not expert document-level relevance judgment; inspect search_judgments.csv for a stronger evaluation.",
        "query_count": len(queries),
        "result_depth": 10,
        "modes": {},
    }
    query_ids = [item["query_id"] for item in queries]
    for mode in MODES:
        mode_rows = [row for row in judgments if row["mode"] == mode]
        report["modes"][mode] = metrics(
            mode_rows, query_ids, latencies_by_mode[mode]
        )

    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    print(f"Saved judgments to {JUDGMENTS_PATH}", flush=True)
    print(f"Saved report to {REPORT_PATH}", flush=True)


if __name__ == "__main__":
    main()
