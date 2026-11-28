CREATE TABLE IF NOT EXISTS collection_members (
  audio_id BIGINT PRIMARY KEY REFERENCES audio_files(id) ON DELETE CASCADE,
  topic_id BIGINT NOT NULL REFERENCES topics(id),
  evidence_chunk_index INTEGER NOT NULL CHECK (evidence_chunk_index >= 0)
);
