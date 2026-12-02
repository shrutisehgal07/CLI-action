UPDATE items
SET task = :task, owner_raw = :owner_raw, due_date = :due_date, status = :status,
    done_origin = :done_origin, done_at = :done_at, orphaned = :orphaned
WHERE id = :id
