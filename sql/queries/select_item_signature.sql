SELECT note_id, line_no, raw_text, checked, due_date FROM occurrences WHERE item_id = :item_id ORDER BY note_id, line_no
