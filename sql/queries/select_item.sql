SELECT id, owner_state, owner_person_id, owner_raw, task, task_key, due_date, status, done_origin, done_at, orphaned FROM items WHERE id = :id
