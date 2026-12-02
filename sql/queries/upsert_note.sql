INSERT INTO notes (path, content_hash, title, meeting_date, date_source, last_ingested_at)
VALUES (:path, :content_hash, :title, :meeting_date, :date_source, :now)
ON CONFLICT (path) DO UPDATE SET
    content_hash     = excluded.content_hash,
    title            = excluded.title,
    meeting_date     = excluded.meeting_date,
    date_source      = excluded.date_source,
    last_ingested_at = excluded.last_ingested_at
