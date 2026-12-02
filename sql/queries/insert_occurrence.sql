INSERT OR IGNORE INTO occurrences (item_id, note_id, line_no, raw_text, form, checked, due_raw, due_date, helper_note)
VALUES (:item_id, :note_id, :line_no, :raw_text, :form, :checked, :due_raw, :due_date, :helper_note)
