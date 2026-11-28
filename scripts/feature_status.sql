SELECT
  count(f.speaker_embedding) AS extracted_files,
  count(*) - count(f.speaker_embedding) AS remaining_files,
  round(100.0 * count(f.speaker_embedding) / NULLIF(count(*), 0), 2) AS percent_complete,
  count(*) FILTER (WHERE speaker_embedding IS NOT NULL) AS speaker_vectors,
  count(*) FILTER (WHERE content_embedding IS NOT NULL) AS content_vectors,
  max(extracted_at) FILTER (WHERE speaker_embedding IS NOT NULL) AS last_completed_at
FROM collection_members m LEFT JOIN audio_features f ON f.audio_id = m.audio_id;
