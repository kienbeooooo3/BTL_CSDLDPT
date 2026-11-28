from functools import lru_cache
from math import ceil

from fastembed import TextEmbedding

from .config import DATASET_ROOT, EMBEDDING_MODEL, EMBEDDING_MODEL_PATH


@lru_cache(maxsize=1)
def get_model():
    return TextEmbedding(
        model_name=EMBEDDING_MODEL,
        cache_dir=str(DATASET_ROOT / "models" / "fastembed"),
        specific_model_path=EMBEDDING_MODEL_PATH,
    )


def encode(value: str) -> list[float]:
    return next(get_model().embed([value])).tolist()


def transcript_chunks(transcript: str) -> list[str]:
    words = transcript.lower().split()
    if not words:
        return []
    chunk_count = ceil(len(words) / 150)
    chunk_size = ceil(len(words) / chunk_count)
    return [" ".join(words[start : start + chunk_size]) for start in range(0, len(words), chunk_size)]
