CREATE TABLE IF NOT EXISTS audio_voice_attributes (
    audio_id BIGINT PRIMARY KEY REFERENCES audio_files(id) ON DELETE CASCADE,
    source_sha256 CHAR(64) NOT NULL,
    extractor_version INTEGER NOT NULL,
    features JSONB NOT NULL CHECK (jsonb_typeof(features) = 'object'),
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audio_content_attributes (
    audio_id BIGINT PRIMARY KEY REFERENCES audio_files(id) ON DELETE CASCADE,
    transcript TEXT NOT NULL,
    word_count INTEGER NOT NULL CHECK (word_count > 0),
    sentence_count INTEGER NOT NULL CHECK (sentence_count > 0),
    char_count INTEGER NOT NULL CHECK (char_count > 0),
    language VARCHAR(16) NOT NULL,
    keywords JSONB NOT NULL,
    term_frequency JSONB NOT NULL,
    tfidf_vector JSONB NOT NULL,
    keyphrase_count INTEGER NOT NULL CHECK (keyphrase_count >= 0),
    main_topic TEXT NOT NULL,
    topic_labels JSONB NOT NULL,
    topic_scores JSONB NOT NULL,
    topic_count INTEGER NOT NULL CHECK (topic_count > 0),
    semantic_category TEXT NOT NULL,
    semantic_keywords JSONB NOT NULL,
    person_entities JSONB NOT NULL,
    organization_entities JSONB NOT NULL,
    location_entities JSONB NOT NULL,
    time_entities JSONB NOT NULL,
    summary TEXT NOT NULL,
    content_type TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Each sparse TF-IDF vector uses terms from this shared corpus vocabulary.
CREATE TABLE IF NOT EXISTS audio_content_idf (
    term TEXT PRIMARY KEY,
    idf DOUBLE PRECISION NOT NULL CHECK (idf >= 1)
);

-- Reuse the indexed BGE vector without duplicating it in the new table.
CREATE OR REPLACE VIEW audio_content_features AS
SELECT c.*, f.content_embedding AS embedding_vector
FROM audio_content_attributes c
JOIN audio_features f USING (audio_id);
