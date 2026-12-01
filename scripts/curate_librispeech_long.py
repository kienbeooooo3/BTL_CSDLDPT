"""Evaluate LibriSpeech-Long clips and publish the collection used for search."""

import argparse
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sqlalchemy import create_engine, text

from app.embedding import get_model


COLLECTION = "librispeech-long"
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search"
)
MINIMUM_FILES = 500
MINIMUM_SECONDS = 120
MINIMUM_WORDS = 200
MINIMUM_SENTENCE_BOUNDARIES = 3
MINIMUM_COHESION = 0.70
MINIMUM_TOPIC_SUPPORT = 0.60
SENTENCE_END = re.compile(r"[.!?](?=\s|$)")

TOPIC_PROFILES = {
    "Family and everyday life": (
        "A domestic scene about parents, children, household chores, meals, home and farm life.",
        "An ordinary day with a family, siblings and relatives at home or in the village.",
    ),
    "Friendship and relationships": (
        "Friends, companions and lovers discuss affection, courtship, marriage, jealousy, trust or betrayal.",
        "A personal encounter or conversation about friendship, love, loyalty, separation or reconciliation.",
    ),
    "Travel and adventure": (
        "A journey or expedition by sea or land with unfamiliar places, obstacles, danger and exploration.",
        "Adventurers travel, escape, explore, survive a voyage or encounter strange places and creatures.",
    ),
    "Conflict and public life": (
        "War, battles, soldiers, military campaigns, political power, government, law and public decisions.",
        "A historical account about rulers, institutions, public life, campaigns or civil conflict.",
    ),
    "Mystery and investigation": (
        "A detective story about a puzzling event, crime, suspicion, evidence, investigation or a discovery.",
        "Characters ponder motives, uncover secrets, follow a clue or face an unexplained threat.",
    ),
    "Nature and animals": (
        "Observations of animals, birds, plants, mountains, forests, weather and the natural landscape.",
        "A story or description of wildlife, plants, scenery or the natural world.",
    ),
    "Belief and moral reflection": (
        "A discussion of religion, God, scripture, faith, philosophy, morals, truth or conscience.",
        "A reflective passage about right and wrong, belief, wisdom, duty, suffering or redemption.",
    ),
    "Work, craft and discovery": (
        "People discuss their work, inventions, science, electricity, craft, trade, business or a profession.",
        "An explanation of a process, skill, occupation, scientific idea or technical discovery.",
    ),
    "Society and personal choices": (
        "Characters confront social expectations, social class, reputation, poverty, education or ambition.",
        "A personal decision shaped by society, manners, economic circumstances or community life.",
    ),
}

REVIEWED_TOPICS = {
    "2094-142345-0001": (
        "Family and everyday life",
        "Domestic work, childcare and family conversations at the Hall Farm.",
    ),
    "4198-12259-0001": (
        "Society and personal choices",
        "A satirical dialogue about drinking at a feast.",
    ),
    "2803-154328-0001": (
        "Travel and adventure",
        "Captives dig a tunnel and Robert arrives to help them escape.",
    ),
    "8254-84205-0001": (
        "Travel and adventure",
        "The scene follows preparations for a perilous escape, including its route and supplies.",
    ),
    "4294-35475-0002": (
        "Travel and adventure",
        "A prince confronts an ogre and rescues a princess.",
    ),
}


def cosine_rows(vectors):
    array = np.asarray(vectors, dtype=np.float32)
    return array / np.linalg.norm(array, axis=1, keepdims=True)


def profile_vectors():
    descriptions = [description for group in TOPIC_PROFILES.values() for description in group]
    encoded = cosine_rows(list(get_model().embed(descriptions)))
    return cosine_rows(encoded.reshape(len(TOPIC_PROFILES), 2, -1).mean(axis=1))


def evaluate(clip, segments, profiles):
    transcript = (DATASET_ROOT / clip["transcript_path"]).read_text(encoding="utf-8").strip()
    word_count = len(transcript.split())
    sentence_boundaries = len(SENTENCE_END.findall(transcript))
    result = {
        "external_id": clip["external_id"],
        "book_title": clip["book_title"],
        "chapter_title": clip["chapter_title"],
        "duration_seconds": round(clip["duration_seconds"], 3),
        "word_count": word_count,
        "sentence_boundaries": sentence_boundaries,
        "included": False,
    }
    if clip["duration_seconds"] < MINIMUM_SECONDS:
        return {**result, "reason": "duration_below_120_seconds"}
    if word_count < MINIMUM_WORDS or sentence_boundaries < MINIMUM_SENTENCE_BOUNDARIES:
        return {**result, "reason": "insufficient_transcript"}
    if len(segments) < 2:
        return {**result, "reason": "insufficient_indexed_chunks"}

    vectors = cosine_rows([np.fromstring(segment["embedding"][1:-1], sep=",") for segment in segments])
    cohesion = float((vectors @ vectors.T)[np.triu_indices(len(vectors), k=1)].mean())
    scores = vectors @ profiles.T
    names = list(TOPIC_PROFILES)
    clip_id = clip["external_id"]
    review = REVIEWED_TOPICS.get(clip_id)
    winner = names.index(review[0]) if review else int(scores.mean(axis=0).argmax())
    evidence_index = int(scores[:, winner].argmax())
    top_two = np.argsort(scores, axis=1)[:, -2:]
    votes = int(np.any(top_two == winner, axis=1).sum())
    if review:
        reason = "selected_after_review"
    elif cohesion < MINIMUM_COHESION:
        reason = "weak_cohesion"
    elif votes / len(segments) < MINIMUM_TOPIC_SUPPORT:
        reason = "weak_topic_support"
    else:
        reason = "selected"
    return {
        **result,
        "included": reason in {"selected", "selected_after_review"},
        "reason": reason,
        "review_note": review[1] if review else None,
        "topic": names[winner],
        "cohesion": round(cohesion, 4),
        "topic_support": votes,
        "chunks": len(segments),
        "evidence_chunk_index": segments[evidence_index]["segment_index"],
        "evidence_text": segments[evidence_index]["transcript"],
    }


def publish(engine, audio_ids, selected):
    schema = Path(__file__).resolve().parents[1] / "database" / "collection.sql"
    with engine.begin() as db:
        db.execute(text(schema.read_text(encoding="utf-8")))
        db.execute(text("LOCK TABLE collection_members IN SHARE ROW EXCLUSIVE MODE"))
        db.execute(
            text("INSERT INTO topics (name) VALUES (:name) ON CONFLICT (name) DO NOTHING"),
            [{"name": topic} for topic in sorted({row["topic"] for row in selected})],
        )
        topic_ids = dict(db.execute(text("SELECT name, id FROM topics")).all())
        db.execute(text("DELETE FROM collection_members"))
        db.execute(
            text(
                """
                INSERT INTO collection_members (audio_id, topic_id, evidence_chunk_index)
                VALUES (:audio_id, :topic_id, :evidence_chunk_index)
                """
            ),
            [
                {
                    "audio_id": audio_ids[row["external_id"]],
                    "topic_id": topic_ids[row["topic"]],
                    "evidence_chunk_index": row["evidence_chunk_index"],
                }
                for row in selected
            ],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Evaluate clips without changing PostgreSQL")
    options = parser.parse_args()

    root = DATASET_ROOT / COLLECTION
    clips = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    engine = create_engine(DATABASE_URL)
    with engine.connect() as db:
        audio_ids = dict(db.execute(text(
            "SELECT external_id, id FROM audio_files WHERE source_split IS DISTINCT FROM 'upload'"
        )).all())
        segments = db.execute(
            text(
                """
                SELECT s.audio_id, s.segment_index, s.transcript, s.embedding::text AS embedding
                FROM transcript_segments s JOIN audio_files a ON a.id = s.audio_id
                WHERE s.embedding IS NOT NULL AND a.source_split IS DISTINCT FROM 'upload'
                ORDER BY s.audio_id, s.segment_index
                """
            )
        ).mappings().all()
    if set(audio_ids) != {clip["external_id"] for clip in clips}:
        raise ValueError("The audio records in PostgreSQL do not match the source manifest")

    segments_by_clip = defaultdict(list)
    for segment in segments:
        segments_by_clip[segment["audio_id"]].append(segment)
    profiles = profile_vectors()
    decisions = [evaluate(clip, segments_by_clip[audio_ids[clip["external_id"]]], profiles) for clip in clips]
    selected = [row for row in decisions if row["included"]]
    print(f"{len(selected)}/{len(decisions)} clips meet the collection criteria", flush=True)
    print(dict(Counter(row["reason"] for row in decisions)), flush=True)
    print(dict(Counter(row["topic"] for row in selected)), flush=True)

    report = root / ("curation_preview.json" if options.preview else "curation.json")
    if not options.preview and len(selected) < MINIMUM_FILES:
        raise ValueError(f"At least {MINIMUM_FILES} qualifying clips are required")
    temporary = report.with_suffix(".json.tmp")
    try:
        temporary.write_text(json.dumps(decisions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not options.preview:
            publish(engine, audio_ids, selected)
        temporary.replace(report)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Saved evaluation to {report}", flush=True)


if __name__ == "__main__":
    main()
