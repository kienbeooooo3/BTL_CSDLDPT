CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS speakers (id BIGSERIAL PRIMARY KEY, external_id TEXT UNIQUE, name TEXT NOT NULL, gender TEXT, description TEXT);
CREATE TABLE IF NOT EXISTS topics (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT);
CREATE TABLE IF NOT EXISTS audio_files (
  id BIGSERIAL PRIMARY KEY, external_id TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
  speaker_id BIGINT REFERENCES speakers(id), topic_id BIGINT REFERENCES topics(id),
  relative_path TEXT NOT NULL, source_url TEXT, license TEXT, language VARCHAR(16) NOT NULL DEFAULT 'en',
  format VARCHAR(16), duration_seconds DOUBLE PRECISION CHECK(duration_seconds IS NULL OR duration_seconds >= 0),
  sample_rate INTEGER, channels SMALLINT, bits_per_sample SMALLINT, file_size BIGINT, sha256 CHAR(64), summary TEXT,
  source_split TEXT, chapter_id TEXT, chapter_title TEXT, book_id TEXT, book_title TEXT, transcript_path TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS transcript_segments (
  id BIGSERIAL PRIMARY KEY, audio_id BIGINT NOT NULL REFERENCES audio_files(id) ON DELETE CASCADE,
  segment_index INTEGER NOT NULL, start_time DOUBLE PRECISION, end_time DOUBLE PRECISION,
  transcript TEXT NOT NULL,
  search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', coalesce(transcript,''))) STORED,
  embedding VECTOR(384), UNIQUE(audio_id,segment_index),
  CHECK ((start_time IS NULL AND end_time IS NULL) OR
         (start_time IS NOT NULL AND end_time IS NOT NULL AND start_time >= 0 AND end_time > start_time))
);
CREATE INDEX IF NOT EXISTS idx_audio_speaker ON audio_files(speaker_id);
CREATE INDEX IF NOT EXISTS idx_audio_topic ON audio_files(topic_id);
CREATE INDEX IF NOT EXISTS idx_segments_audio ON transcript_segments(audio_id);
CREATE INDEX IF NOT EXISTS idx_segments_fts ON transcript_segments USING GIN(search_vector);
CREATE INDEX IF NOT EXISTS idx_segments_embedding_hnsw ON transcript_segments USING hnsw (embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS audio_features (
  audio_id BIGINT PRIMARY KEY REFERENCES audio_files(id) ON DELETE CASCADE,
  content_embedding VECTOR(384) NOT NULL,
  speaker_embedding VECTOR(192),
  mfcc_mean VECTOR(13),
  pitch_mean_hz DOUBLE PRECISION,
  pitch_std_hz DOUBLE PRECISION,
  rms_energy DOUBLE PRECISION,
  spectral_centroid_hz DOUBLE PRECISION,
  speaking_rate_wpm DOUBLE PRECISION,
  analyzed_seconds DOUBLE PRECISION,
  speaker_model TEXT,
  extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audio_features_content_hnsw ON audio_features USING hnsw (content_embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_audio_features_speaker_hnsw ON audio_features USING hnsw (speaker_embedding vector_cosine_ops);
INSERT INTO topics(name) VALUES
 ('Technology'),('Education'),('Environment'),('Health'),('Psychology'),
 ('Business'),('Science'),('Society'),('Culture'),('Personal development')
ON CONFLICT(name) DO NOTHING;
