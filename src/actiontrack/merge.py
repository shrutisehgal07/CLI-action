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
) -> tuple[int, bool]:
    """Return (item id, created). A new item starts open with this occurrence's values;
    ``recompute_item`` then settles status, due date and display text."""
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
        "status": "open",
        "done_origin": None,
        "done_at": None,
    })
    item_id = cur.lastrowid
    for person_id in owner.candidate_ids:
        conn.execute(db.query("insert_item_candidate"), {"item_id": item_id, "person_id": person_id})
    return item_id, True


def item_identity(conn: sqlite3.Connection, item: sqlite3.Row) -> OwnerIdentity:
    """The owner identity of a stored item (resolved person, candidate set or unassigned)."""
    if item["owner_state"] == "resolved":
        return OwnerIdentity("resolved", item["owner_person_id"])
    if item["owner_state"] == "ambiguous":
        ids = tuple(r["person_id"] for r in conn.execute(
            db.query("select_item_candidate_ids"), {"item_id": item["id"]}).fetchall())
        return OwnerIdentity("ambiguous", None, ids)
    return OwnerIdentity("unassigned")


def recompute_item(conn: sqlite3.Connection, item_id: int, lookup) -> bool:
    """Settle an item's derived state from its remaining occurrences; True when it changed.

    * no occurrences: orphaned = 1, every other value kept (DM-029, DM-037);
    * done: sticky; otherwise done when any occurrence is ticked, origin ``note`` and
      ``done_at`` the meeting date of the first tick (DM-017, DM-038);
    * due date: the earliest non-null occurrence due date (DM-018);
    * display ``task`` / ``owner_raw``: from the newest note by meeting date, path
      ascending on ties (DM-036). ``lookup(path, identity, task_key)`` gives them from
      the parsed note, or None when that note is not in this run (values are kept).
    """
    item = conn.execute(db.query("select_item"), {"id": item_id}).fetchone()
    occs = conn.execute(db.query("select_item_occurrences"), {"item_id": item_id}).fetchall()
    before = tuple(item)
    values = {
        "id": item_id, "task": item["task"], "owner_raw": item["owner_raw"],
        "due_date": item["due_date"], "status": item["status"],
        "done_origin": item["done_origin"], "done_at": item["done_at"], "orphaned": 1,
    }
    if occs:
        values["orphaned"] = 0
        dues = [o["due_date"] for o in occs if o["due_date"]]
        values["due_date"] = min(dues) if dues else None
        if item["status"] != "done":
            ticks = [o for o in occs if o["checked"]]
            if ticks:
                first = min(ticks, key=lambda o: (o["meeting_date"], o["path"], o["line_no"]))
                values.update(status="done", done_origin="note", done_at=first["meeting_date"])
        shown = lookup(occs[0]["path"], item_identity(conn, item), item["task_key"])
        if shown:
            values["task"], values["owner_raw"] = shown
    conn.execute(db.query("update_item_state"), values)
    after = tuple(conn.execute(db.query("select_item"), {"id": item_id}).fetchone())
    return after != before
