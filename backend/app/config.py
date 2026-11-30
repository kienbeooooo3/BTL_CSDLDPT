import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://audio_user:audio_password@localhost:5432/audio_search")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
EMBEDDING_MODEL_PATH = os.getenv("EMBEDDING_MODEL_PATH")
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", str(PROJECT_ROOT / "dataset"))).resolve()
DEMO_ROOT = Path(os.getenv("DEMO_ROOT", str(PROJECT_ROOT / "demo"))).resolve()
ALLOWED_AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".sph"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
