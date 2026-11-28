"""Build corpus-wide text attributes from the original LibriSpeech-Long transcripts."""

from collections import Counter
from math import log, sqrt
import re

import numpy as np


STOP_WORDS = frozenset("""
    a about above after again against all am an and any are as at back be because been before being
    below between both but by can could did do does doing down during each few for from further get
    give go had has have having he her here hers herself him himself his how i if in into is it its
    itself just let like made make may me might more most much my myself no nor not now of off on
    once one only or other ought our ours ourselves out over own said same say see shall she should
    so some still such take than that the their theirs them themselves then there these they thing
    this those through thus to too under until unto up upon us very was way we well were what when
    where which while who whom why will with would you your yours yourself yourselves
""".split())
TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*|\d+", re.UNICODE)
SENTENCE = re.compile(r""".+?(?:[.!?]+["'”’)]*(?=\s|$)|$)""")

# LibriSpeech-Long transcripts are uppercased. These rules use lexical cues, not case.
PERSON = re.compile(
    r"\b(?:mister|missus|miss|mrs|mr|dr|doctor|sir|lady|lord|captain|colonel|professor|king|queen)"
    r"\.?\s+([a-z][a-z'-]{2,})(?:'s\b)?"
)
LOCATIONS = (
    "africa", "america", "asia", "australia", "boston", "britain", "canada", "china", "england", "europe",
    "france", "germany", "greece", "hamburg", "illinois", "india", "ireland", "italy", "japan",
    "london", "new york", "paris", "perth", "plymouth", "rome", "russia", "scotland", "spain",
    "united states", "wales", "washington", "wittenberg",
)
ORGANIZATIONS = (
    "bank of england", "british museum", "british navy", "church of christ",
    "church of jesus christ of latter day saints", "church of saint sauveur", "east india company",
    "east india house", "edison electric light company", "english parliament",
    "first church of raymond", "government of ireland", "hamburg museum", "house of commons",
    "house of lords", "illinois college", "modern lighting company", "museum of natural history",
    "plymouth college", "royal society", "spanish army", "united states congress",
    "university of cambridge", "university of oxford", "university of paris", "wittenberg university",
)
CONGRESS_CONTEXT = re.compile(r"\b(?:members? of congress|congress (?:had|passed|voted|prescribed))\b")
MONTH = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
)
WEEKDAY = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
NUMBER = r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
TIME = re.compile(
    rf"\b(?:\d{{1,2}}(?:st|nd|rd|th)?(?: of)? (?:{MONTH})|(?:{MONTH}) \d{{1,2}}(?:st|nd|rd|th)?"
    rf"|(?:{WEEKDAY})|(?:1[0-9]{{3}}|20[0-9]{{2}})|{NUMBER} o'clock"
    r"|(?:seventeen|eighteen|nineteen|twenty) hundred(?: and [a-z]+(?:[ -][a-z]+)?)?"
    r"|(?:this|that|next|last|every) (?:morning|afternoon|evening|night|week|month|year)"
    r"|yesterday|tomorrow|noon|midnight)\b"
)

CONTENT_FIELDS = (
    "transcript", "word_count", "sentence_count", "char_count", "language",
    "keywords", "term_frequency", "tfidf_vector", "keyphrase_count",
    "main_topic", "topic_labels", "topic_scores", "topic_count",
    "semantic_category", "semantic_keywords",
    "person_entities", "organization_entities", "location_entities", "time_entities",
    "summary", "content_type", "embedding_model",
)
JSON_FIELDS = frozenset({
    "keywords", "term_frequency", "tfidf_vector", "topic_labels", "topic_scores", "semantic_keywords",
    "person_entities", "organization_entities", "location_entities", "time_entities",
})


def tokens(value: str) -> list[str]:
    return TOKEN.findall(value.casefold().replace("’", "'"))


def term_frequency(value: str) -> Counter:
    return Counter(word for word in tokens(value)
                   if len(word) > 1 and word not in STOP_WORDS and not word.endswith("n't"))


def corpus_idf(documents: list[Counter]) -> dict[str, float]:
    document_frequency = Counter()
    for document in documents:
        document_frequency.update(document.keys())
    return {term: 1 + log((len(documents) + 1) / (count + 1))
            for term, count in document_frequency.items()}


def tfidf_vector(document: Counter, idf: dict[str, float]) -> dict[str, float]:
    weighted = {term: count * idf[term] for term, count in document.items() if term in idf}
    norm = sqrt(sum(weight ** 2 for weight in weighted.values()))
    return {term: weight / norm for term, weight in weighted.items()}


def top_terms(weights: dict[str, float], limit: int) -> list[str]:
    return sorted(weights, key=lambda term: (-weights[term], term))[:limit]


def lexicon_matches(value: str, vocabulary: tuple[str, ...]) -> list[str]:
    return [term for term in vocabulary if re.search(rf"\b{re.escape(term)}\b", value)]


def entities(value: str) -> dict[str, list[str]]:
    lowered = " ".join(value.casefold().replace("’", "'").split())
    organizations = lexicon_matches(lowered, ORGANIZATIONS)
    if "united states congress" not in organizations and CONGRESS_CONTEXT.search(lowered):
        organizations.append("congress")
    for organization in organizations:
        lowered = re.sub(rf"\b{re.escape(organization)}\b", " ", lowered)
    locations = lexicon_matches(lowered, LOCATIONS)
    people = [matched.removesuffix("'s") for matched in PERSON.findall(lowered)]
    filtered = set(locations) | STOP_WORDS | {"and", "himself", "young", "old"}
    return {
        "person_entities": sorted({name for name in people if name not in filtered}),
        "organization_entities": sorted(organizations),
        "location_entities": locations,
        "time_entities": sorted(set(TIME.findall(lowered))),
    }


def summarize(sentences: list[str], weights: dict[str, float]) -> str:
    candidates = [(index, term_frequency(sentence)) for index, sentence in enumerate(sentences)]
    candidates.sort(key=lambda pair: (-sum(weights.get(key, 0) for key in pair[1]) / sqrt(max(1, len(pair[1]))), pair[0]))
    selected = sorted(index for index, _ in candidates[:3])
    return " ".join(sentences[index] for index in selected)


def extract_content(
    transcript: str, language: str, main_topic: str, evidence: str,
    weights: dict[str, float], frequency: Counter, topic_scores: dict[str, float],
    embedding_model: str,
) -> dict:
    normalized = " ".join(transcript.split())
    sentences = [segment.strip() for segment in SENTENCE.findall(normalized) if segment.strip()]
    if not sentences or not frequency:
        raise ValueError("empty transcript or no indexable terms")
    ranked_topics = sorted(topic_scores, key=lambda topic: (-topic_scores[topic], topic))
    labels = [main_topic, *(name for name in ranked_topics if name != main_topic)][:3]
    keywords = top_terms(weights, limit=12)
    evidence_terms = term_frequency(evidence)
    semantic_keywords = top_terms({term: weight for term, weight in weights.items() if term in evidence_terms}, limit=8)
    return {
        "transcript": transcript,
        "word_count": len(transcript.split()),
        "sentence_count": len(sentences),
        "char_count": len(transcript),
        "language": language,
        "keywords": keywords,
        "term_frequency": dict(frequency),
        "tfidf_vector": weights,
        "keyphrase_count": len(keywords),
        "main_topic": main_topic,
        "topic_labels": labels,
        "topic_scores": topic_scores,
        "topic_count": len(labels),
        "semantic_category": ranked_topics[0],
        "semantic_keywords": semantic_keywords,
        **entities(transcript),
        "summary": summarize(sentences, weights),
        "content_type": "audiobook_excerpt",
        "embedding_model": embedding_model,
    }


def score_topics(segments: list[str], profiles: np.ndarray, names: list[str]) -> dict[str, float]:
    vectors = np.asarray([np.fromstring(vector[1:-1], sep=",", dtype=np.float32) for vector in segments])
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if np.any(norms <= 0) or vectors.shape[1] != profiles.shape[1]:
        raise ValueError("invalid segment embeddings")
    scores = ((vectors / norms) @ profiles.T).mean(axis=0)
    return {name: float(score) for name, score in zip(names, scores, strict=True)}
