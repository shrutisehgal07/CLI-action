SELECT o.id, o.note_id, o.line_no, o.checked, o.due_date, n.path, n.meeting_date
FROM occurrences o JOIN notes n ON n.id = o.note_id
WHERE o.item_id = :item_id
ORDER BY n.meeting_date DESC, n.path ASC, o.line_no ASC
