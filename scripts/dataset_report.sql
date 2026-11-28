SELECT source_split, count(*) source_files, count(m.audio_id) searchable_files
FROM audio_files a LEFT JOIN collection_members m ON m.audio_id = a.id
GROUP BY GROUPING SETS ((source_split), ())
ORDER BY source_split NULLS LAST;

SELECT count(*) files, count(DISTINCT speaker_id) speakers,
       count(DISTINCT chapter_id) chapters, count(DISTINCT book_id) books,
       round((sum(duration_seconds) / 3600.0)::numeric, 2) total_hours,
       min(duration_seconds) min_seconds, max(duration_seconds) max_seconds,
       sum(file_size) bytes
FROM collection_members m JOIN audio_files a ON a.id = m.audio_id;

SELECT t.name topic, count(*) files
FROM collection_members m JOIN topics t ON t.id = m.topic_id
GROUP BY t.name ORDER BY files DESC, t.name;
