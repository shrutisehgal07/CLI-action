"""Items, duplicate keys and merging (DM-012..DM-016, DM-034, DM-035).

Two occurrences belong to one item exactly when they share the duplicate key:
(owner identity, task_key). The owner identity is the resolved person, the
sorted set of candidate people (ambiguous), or one shared "unassigned" identity.
The key is computed here; ``items`` stores exactly the columns the spec lists.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from actiontrack import db


@dataclass(frozen=True)
class OwnerIdentity:
    state: str                      # resolved | ambiguous | unassigned
    person_id: int | None = None    # resolved owner
    candidate_ids: tuple[int, ...] = ()  # sorted ambiguous candidates


def find_item(conn: sqlite3.Connection, owner: OwnerIdentity, task_key: str) -> int | None:
    """The existing item with this duplicate key, orphaned or not, else None."""
    if owner.state == "resolved":
        row = conn.execute(db.query("find_item_resolved"),
                           {"person_id": owner.person_id, "task_key": task_key}).fetchone()
        return row["id"] if row else None
    if owner.state == "unassigned":
        row = conn.execute(db.query("find_item_unassigned"), {"task_key": task_key}).fetchone()
        return row["id"] if row else None
    for row in conn.execute(db.query("find_items_ambiguous"), {"task_key": task_key}).fetchall():
        have = tuple(r["person_id"] for r in conn.execute(
            db.query("select_item_candidate_ids"), {"item_id": row["id"]}).fetchall())
        if have == owner.candidate_ids:
            return row["id"]
    return None


def find_or_create_item(
    conn: sqlite3.Connection,
    owner: OwnerIdentity,
    owner_raw: str,
    task: str,
    task_key: str,
    due_date: str | None,
    checked: bool,
    meeting_date: str,
) -> tuple[int, bool]:
    """Return (item id, created). A new item starts from this occurrence's values;
    a later recompute (T-DM-02) settles status, due date and display text."""
    existing = find_item(conn, owner, task_key)
    if existing is not None:
        return existing, False
    cur = conn.execute(db.query("insert_item"), {
        "owner_state": owner.state,
        "owner_person_id": owner.person_id,
        "owner_raw": owner_raw,
        "task": task,
        "task_key": task_key,
        "due_date": due_date,
        "status": "done" if checked else "open",
        "done_origin": "note" if checked else None,
        "done_at": meeting_date if checked else None,
    })
    item_id = cur.lastrowid
    for person_id in owner.candidate_ids:
        conn.execute(db.query("insert_item_candidate"), {"item_id": item_id, "person_id": person_id})
    return item_id, True
