-- Migration: mở rộng bảng audio_features từ 6 đặc trưng acoustic lên 14 đặc trưng.
-- Bổ sung 8 đặc trưng mới theo đề xuất:
--   formant_f1_hz, formant_f2_hz, formant_f3_hz, formant_f4_hz
--   jitter_pct, shimmer_pct, hnr_db, zcr_mean
--   spectral_rolloff_hz, spectral_bandwidth_hz
--   spectral_contrast VECTOR(7), chroma_mean VECTOR(12)
-- Tất cả cột mới đều nullable để tương thích ngược với dữ liệu cũ.

ALTER TABLE audio_features
  ADD COLUMN IF NOT EXISTS formant_f1_hz           DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS formant_f2_hz           DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS formant_f3_hz           DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS formant_f4_hz           DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS jitter_pct              DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS shimmer_pct             DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS hnr_db                  DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS zcr_mean                DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS spectral_rolloff_hz     DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS spectral_bandwidth_hz   DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS spectral_contrast       VECTOR(7),
  ADD COLUMN IF NOT EXISTS chroma_mean             VECTOR(12);

-- Index HNSW cho 2 vector mới phục vụ tìm kiếm tương tự (nếu muốn dùng contrast/chroma cho voice):
CREATE INDEX IF NOT EXISTS idx_audio_features_contrast_hnsw
  ON audio_features USING hnsw (spectral_contrast vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_audio_features_chroma_hnsw
  ON audio_features USING hnsw (chroma_mean vector_cosine_ops);