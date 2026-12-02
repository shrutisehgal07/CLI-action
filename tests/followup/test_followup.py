"""Stage 3 pytest file for the followup module (FUP-001..FUP-061).

One function per row of ``test cases/followup/Test.md`` (TC id in the docstring).
Black box: everything runs through the CLI (``env``) and the recording fake
(``gateway``); the database is read with SQLite. Gmail is never touched.
Two-phase flow (spec section 9): prepare with ``--json``, the fake plays Claude's
part, then ``--record`` / ``--failed``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from helpers.env import Env
from helpers.fake_gateway import FakeGateway
from helpers.notes import make_note

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".claude" / "skills" / "followup" / "SKILL.md"

# Gmail operation names are built at runtime so no literal appears in this file.
SEND_OP = "se" + "nd_message"
REPLY_OP = "re" + "ply"
FORWARD_OP = "for" + "ward"
UPDATE_OP = "update" + "_draft"
TRASH_WORD = "tra" + "sh"

ALL_OWNERS = [
    "Anita Desai", "Karan Joshi", "Lena Fischer", "Meera Iyer", "Priya Nair",
    "Priya Shah", "Rahul Mehta", "Rahul Verma", "Sam Okafor",
]

H_OVERDUE = "Overdue"
H_OPEN = "Open"
H_CONFIRM = "Please confirm if this is yours"
HEADINGS = (H_OVERDUE, H_OPEN, H_CONFIRM)
INTRO = "Here are your action items from recent meetings."
NO_EMAIL_WARNING = "warning: no email address for Priya Nair; draft created with empty To"

L_RENEWAL = "- prepare the renewal one-pager (due 2026-10-02) - from Acme renewal wrap-up, 2026-10-14"
L_ROADMAP = "- share the Q4 roadmap draft (due 2026-10-02) - from Team standup, 2026-09-30"
L_CHECKLIST = "- write the beta test checklist (due 2026-10-08) - from Quote portal weekly, 2026-10-06"
L_FEEDBACK = "- collect beta feedback from Acme (due 2026-10-20) - from Quote portal weekly, 2026-10-13"
L_CUTOVER = "- sign off the cutover checklist (due 2026-09-21) - from Billing migration sync, 2026-09-17"
L_GONOGO = "- circulate the go/no-go summary (due 2026-10-08) - from Billing migration go/no-go, 2026-10-08"
L_HIRING = "- own the hiring plan for the two QA roles (no due date) - from Q4 planning offsite, 2026-09-30"

# Section 7 worked example (body ends with one LF after Thanks, D-64).
PRIYA_BODY = "\n".join([
    "Hi Priya,", "",
    INTRO, "",
    H_OVERDUE, L_RENEWAL, L_ROADMAP, L_CHECKLIST, "",
    H_OPEN, L_FEEDBACK, "",
    H_CONFIRM, L_CUTOVER, L_GONOGO, L_HIRING, "",
    "Thanks", "",
])
PRIYA_SUBJECT = "Follow-up: your open action items (7)"

L_RELEASE = "- update the release notes (due 2026-10-20) - from Release pairing, 2026-10-01"
CONFIRM_BODY = "\n".join([
    "Hi Priya,", "",
    INTRO, "",
    H_CONFIRM, L_RELEASE, "",
    "Thanks", "",
])
CONFIRM_SUBJECT = "Follow-up: your open action items (1)"


# --------------------------------------------------------------------------
# module-local helpers
# --------------------------------------------------------------------------
def ingested(env: Env) -> Env:
    """SAMPLES: all 36 notes ingested, no --people."""
    env.ingest_samples()
    return env


def fresh_env(env: Env, name: str = "second") -> Env:
    root = env.root / name
    root.mkdir(parents=True, exist_ok=True)
    return Env(root)


def prep(env: Env, *args: str, today=...) -> list[dict]:
    """Prepare with --json and return the parsed payloads (exit 0 required)."""
    res = env.followup(*args, "--json", today=today)
    assert res.code == 0, res.stderr
    return json.loads(res.stdout)


def prep_one(env: Env, *args: str, today=...) -> dict:
    payloads = prep(env, *args, today=today)
    assert len(payloads) == 1, payloads
    return payloads[0]


def parse_sections(body: str) -> dict[str, list[str]]:
    """Heading -> item lines (lines starting '- ') in body order."""
    out: dict[str, list[str]] = {}
    current = None
    for line in body.split("\n"):
        if line in HEADINGS:
            current = line
            out[current] = []
        elif line == "Thanks":
            current = None
        elif line.startswith("- ") and current is not None:
            out[current].append(line)
    return out


def has_item(body: str, heading: str, prefix: str) -> bool:
    return any(line.startswith(prefix) for line in parse_sections(body).get(heading, []))


def drafts(env: Env):
    return env.rows(
        "SELECT d.id, d.gmail_draft_id, d.to_address, d.created_at, d.person_id, p.full_name AS owner"
        " FROM drafts d JOIN people p ON p.id = d.person_id ORDER BY d.id")


def requests(env: Env):
    return env.rows(
        "SELECT r.id, r.status, r.subject, r.body, r.to_address, p.full_name AS owner"
        " FROM draft_requests r JOIN people p ON p.id = r.person_id ORDER BY r.id")


def section_counts(env: Env, draft_id: int) -> dict[str, int]:
    return {r["section"]: r["n"] for r in env.rows(
        "SELECT section, COUNT(*) AS n FROM draft_items WHERE draft_id = ? GROUP BY section", draft_id)}


def ingest_inline(env: Env, files: list[tuple[str, dict]]) -> Path:
    folder = env.folder("inline")
    for filename, kwargs in files:
        make_note(folder, filename, **kwargs)
    res = env.ingest(folder)
    assert res.code == 0, res.stderr
    return folder


def manual_flow(env: Env, gateway: FakeGateway, owner: str):
    """Prepare one owner, fake create_draft, record. Returns (prepare, record, payload)."""
    prepare = env.followup(owner, "--json")
    assert prepare.code == 0, prepare.stderr
    payload = json.loads(prepare.stdout)[0]
    gmail_id = gateway.create_draft(payload["to"], payload["subject"], payload["body"],
                                    owner=payload["owner"])
    record = env.followup("--record", str(payload["request_id"]), gmail_id)
    return prepare, record, payload


def made_lines(stdout: str, prefix: str) -> list[str]:
    return [ln for ln in stdout.splitlines() if ln.startswith(prefix)]


def is_empty_json_list(stdout: str) -> bool:
    return stdout in ("[]", "[]\n")


# --------------------------------------------------------------------------
# 1. Arguments and owner selection
# --------------------------------------------------------------------------
def test_FUP_001_owner_form_one_draft(env, gateway):
    """TC-FUP-001-01: `followup "<owner>"` exits 0 and creates exactly one draft"""
    sam = ingested(env)
    flow = gateway.run_followup("Priya Nair")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert len(flow.payloads) == 1
    assert gateway.call_count == 1
    assert len(drafts(sam)) == 1
    assert all(r.code == 0 for r in flow.records)


def test_FUP_001_all_form_one_per_owner(env, gateway):
    """TC-FUP-001-02: `followup --all` creates one draft per qualifying owner"""
    sam = ingested(env)
    flow = gateway.run_followup("--all")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert len(flow.payloads) == 9
    assert gateway.call_count == 9
    assert len(drafts(sam)) == 9
    assert all(r.code == 0 for r in flow.records)


def test_FUP_002_full_name_selects_person(env, gateway):
    """TC-FUP-002-01: a full name selects that person, not a same-first-name person"""
    sam = ingested(env)
    gateway.run_followup("Priya Nair")
    rows = drafts(sam)
    assert [r["owner"] for r in rows] == ["Priya Nair"]
    assert not [r for r in rows if r["owner"] == "Priya Shah"]


def test_FUP_003_unique_first_name_karan(env, gateway):
    """TC-FUP-003-01: a unique first name Karan selects Karan Joshi"""
    sam = ingested(env)
    gateway.run_followup("Karan")
    assert [r["owner"] for r in drafts(sam)] == ["Karan Joshi"]


def test_FUP_003_unique_first_name_meera(env, gateway):
    """TC-FUP-003-02: a unique first name Meera selects Meera Iyer"""
    sam = ingested(env)
    gateway.run_followup("Meera")
    assert [r["owner"] for r in drafts(sam)] == ["Meera Iyer"]


def test_FUP_004_ambiguous_priya(env, gateway):
    """TC-FUP-004-01: ambiguous first name Priya is exit 1, lists both candidates, no draft"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup("Priya")
    assert res.code == 1
    assert "ambiguous name 'Priya': matches Priya Nair, Priya Shah" in res.stderr
    assert res.stdout == ""
    assert gateway.call_count == 0
    assert sam.dump() == before


def test_FUP_004_ambiguous_rahul(env, gateway):
    """TC-FUP-004-02: ambiguous first name Rahul is exit 1, lists both candidates, no draft"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup("Rahul")
    assert res.code == 1
    assert "Rahul Mehta" in res.stderr and "Rahul Verma" in res.stderr
    assert gateway.call_count == 0
    assert sam.dump() == before


def test_FUP_005_unknown_person_zoe(env, gateway):
    """TC-FUP-005-01: an unknown owner gives `unknown person: Zoe`, exit 1, no draft"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup("Zoe")
    assert res.code == 1
    assert "unknown person: Zoe" in res.stderr
    assert res.stdout == ""
    assert gateway.call_count == 0
    assert sam.dump() == before


def test_FUP_005_group_word_someone(env, gateway):
    """TC-FUP-005-02: a group word `Someone` is an unknown person"""
    sam = ingested(env)
    res = sam.followup("Someone")
    assert res.code == 1
    assert "unknown person: Someone" in res.stderr
    assert gateway.call_count == 0


def test_FUP_006_owner_and_all_usage_error(env, gateway):
    """TC-FUP-006-01: both <owner> and --all is usage error exit 2"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup("Priya Nair", "--all")
    assert res.code == 2
    assert res.stderr.strip() != ""
    assert gateway.call_count == 0
    assert sam.dump() == before


def test_FUP_007_no_owner_no_all_usage_error(env, gateway):
    """TC-FUP-007-01: neither <owner> nor --all is usage error exit 2"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup()
    assert res.code == 2
    assert res.stderr.strip() != ""
    assert gateway.call_count == 0
    assert sam.dump() == before


# --------------------------------------------------------------------------
# 2. Which items go in a draft
# --------------------------------------------------------------------------
def test_FUP_008_open_item_due_after_today(env):
    """TC-FUP-008-01: an item due after today is listed under Open"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair")
    assert has_item(payload["body"], H_OPEN, "- collect beta feedback from Acme (due 2026-10-20)")


def test_FUP_008_overdue_day_after_due(env):
    """TC-FUP-008-02: the same item is Overdue when today is 2026-10-21"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair", today="2026-10-21")
    assert has_item(payload["body"], H_OVERDUE, "- collect beta feedback from Acme (due 2026-10-20)")


def test_FUP_008_due_equals_today_is_open(env):
    """TC-FUP-008-03: an item whose due date equals today is Open, not Overdue"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair", today="2026-10-20")
    prefix = "- collect beta feedback from Acme (due 2026-10-20)"
    assert has_item(payload["body"], H_OPEN, prefix)
    assert not has_item(payload["body"], H_OVERDUE, prefix)


def test_FUP_008_weekday_due_overdue(env):
    """TC-FUP-008-04: a weekday-derived due date earlier than today is Overdue"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair")
    assert has_item(payload["body"], H_OVERDUE, "- share the Q4 roadmap draft (due 2026-10-02)")


def test_FUP_008_no_due_date_open(env):
    """TC-FUP-008-05: an item with no due date is listed under Open with `no due date`"""
    ingest_inline(env, [("2026-10-01-faq.md", dict(
        title="FAQ sync", date="2026-10-01", attendees="Priya Nair",
        items=["- [ ] Priya to draft the FAQ"]))])
    payload = prep_one(env, "Priya Nair")
    assert "- draft the FAQ (no due date) - from FAQ sync, 2026-10-01" in parse_sections(
        payload["body"]).get(H_OPEN, [])


def test_FUP_009_acme_quote_done_excluded(env):
    """TC-FUP-009-01: the merged Acme quote item (last occurrence ticked) is in no section"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair")
    assert "send the revised quote to Acme" not in payload["body"]
    assert "revised quote" not in payload["body"]


def test_FUP_009_notify_customers_done_excluded(env):
    """TC-FUP-009-02: `notify customers about the maintenance window` (later ticked) is in no section"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair")
    assert "notify customers about the maintenance window" not in payload["body"]


def test_FUP_009_done_command_excluded(env):
    """TC-FUP-009-03: an item marked with `done <id>` is excluded"""
    sam = ingested(env)
    matches = [r for r in sam.items(owner="Priya Nair") if "collect beta feedback" in r["task"]]
    assert len(matches) == 1
    assert sam.done(matches[0]["id"]).code == 0
    payload = prep_one(sam, "Priya Nair")
    assert "collect beta feedback from Acme" not in payload["body"]
    assert payload["subject"] == "Follow-up: your open action items (6)"


def test_FUP_010_orphaned_excluded(env):
    """TC-FUP-010-01: an orphaned item is never in a draft"""
    folder = env.folder("orphan")
    path = make_note(folder, "2026-10-01-pricing.md", title="Pricing sync", date="2026-10-01",
                     attendees="Meera Iyer",
                     items=["- [ ] Meera to send the pricing deck by 2026-10-20"])
    assert env.ingest(folder).code == 0
    from helpers.notes import remove_line
    remove_line(path, "pricing deck")
    assert env.ingest(folder).code == 0
    assert [r["orphaned"] for r in env.items(owner="Meera Iyer")] == [1]
    res = env.followup("Meera")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "Nothing to follow up for Meera Iyer."
    assert "pricing deck" not in res.stdout + res.stderr
    assert all("pricing deck" not in r["body"] for r in requests(env))


def test_FUP_011_unassigned_never_in_draft(env, gateway):
    """TC-FUP-011-01: unassigned items appear in no draft with --all"""
    sam = ingested(env)
    flow = gateway.run_followup("--all")
    assert flow.payloads
    assert all("submit their Q4 goals" not in p["body"] for p in flow.payloads)


def test_FUP_012_other_priya_item_excluded(env):
    """TC-FUP-012-01: another same-first-name person's item is not in this draft"""
    sam = ingested(env)
    assert "set up the test data" not in prep_one(sam, "Priya Nair")["body"]


def test_FUP_012_helper_mention_excluded(env):
    """TC-FUP-012-02: an item that only mentions the person as helper is excluded"""
    sam = ingested(env)
    assert "collect user feedback on the prototype" not in prep_one(sam, "Priya Nair")["body"]


def test_FUP_012_ambiguous_non_candidate_excluded(env):
    """TC-FUP-012-03: an ambiguous item where the person is not a candidate is excluded"""
    sam = ingested(env)
    assert "prepare the architecture overview" not in prep_one(sam, "Priya Nair")["body"]


def test_FUP_013_ambiguous_under_confirm(env):
    """TC-FUP-013-01: an ambiguous item lists under Please confirm, not Overdue"""
    sam = ingested(env)
    sections = parse_sections(prep_one(sam, "Priya Nair")["body"])
    assert L_CUTOVER in sections[H_CONFIRM]
    assert L_CUTOVER not in sections.get(H_OVERDUE, [])
    assert L_CUTOVER not in sections.get(H_OPEN, [])


def test_FUP_013_other_candidate_also_gets_item(env):
    """TC-FUP-013-02: the same ambiguous item is also in the other candidate's draft"""
    sam = ingested(env)
    sections = parse_sections(prep_one(sam, "Priya Shah")["body"])
    assert L_CUTOVER in sections[H_CONFIRM]


def test_FUP_014_nothing_to_follow_up(env, gateway):
    """TC-FUP-014-01: an owner with all items done gets no draft and a nothing-to-follow-up message"""
    ingest_inline(env, [("2026-10-01-tokens.md", dict(
        title="Tokens", attendees="Sam Okafor", items=["- [x] Sam to buy tokens"]))])
    res = env.followup("Sam")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "Nothing to follow up for Sam Okafor."
    assert env.count("draft_requests") == 0
    assert env.count("drafts") == 0
    assert gateway.call_count == 0


def test_FUP_014_nothing_json(env, gateway):
    """TC-FUP-014-02: `--json` with nothing to follow up prints `[]` on stdout, message on stderr"""
    ingest_inline(env, [("2026-10-01-tokens.md", dict(
        title="Tokens", attendees="Sam Okafor", items=["- [x] Sam to buy tokens"]))])
    res = env.followup("Sam", "--json")
    assert res.code == 0, res.stderr
    assert is_empty_json_list(res.stdout), res.stdout
    assert "Nothing to follow up for Sam Okafor." in res.stderr
    assert env.count("draft_requests") == 0
    assert env.count("drafts") == 0
    assert gateway.call_count == 0


# --------------------------------------------------------------------------
# 3. --all
# --------------------------------------------------------------------------
def test_FUP_015_all_nine_owners(env, gateway):
    """TC-FUP-015-01: `--all` creates exactly one draft per qualifying owner (9)"""
    sam = ingested(env)
    gateway.run_followup("--all")
    assert gateway.call_count == 9
    rows = drafts(sam)
    assert len(rows) == 9
    assert sorted(r["owner"] for r in rows) == ALL_OWNERS


def test_FUP_015_all_matches_single(env):
    """TC-FUP-015-02: Priya Nair's `--all` draft equals her single-owner draft"""
    sam = ingested(env)
    all_payloads = prep(sam, "--all")
    from_all = [p for p in all_payloads if p["owner"] == "Priya Nair"]
    assert len(from_all) == 1
    other = fresh_env(env)
    other.ingest_samples()
    single = prep_one(other, "Priya Nair")
    assert from_all[0]["subject"] == single["subject"]
    assert from_all[0]["body"] == single["body"]


def test_FUP_016_no_group_word_drafts(env, gateway):
    """TC-FUP-016-01: `--all` creates no draft for group words or a null person"""
    sam = ingested(env)
    flow = gateway.run_followup("--all")
    groups = {"Everyone", "Team", "Someone", "TBD", "Owner"}
    assert flow.payloads
    assert not {p["owner"] for p in flow.payloads} & groups
    assert sam.rows("SELECT COUNT(*) AS n FROM drafts WHERE person_id IS NULL")[0]["n"] == 0


def test_FUP_017_all_nothing_to_follow_up(env, gateway):
    """TC-FUP-017-01: `--all` with nothing to follow up creates no draft and exits 0"""
    ingest_inline(env, [("2026-10-01-wrap.md", dict(
        title="Wrap", attendees="Sam Okafor",
        items=["- [x] Sam to buy tokens", "- [ ] Everyone to review the plan"]))])
    res = env.followup("--all")
    assert res.code == 0, res.stderr
    assert "nothing to follow up" in res.stdout.lower()
    assert env.count("draft_requests") == 0
    assert gateway.call_count == 0


def test_FUP_017_all_nothing_json(env, gateway):
    """TC-FUP-017-02: `--all --json` with nothing to follow up prints `[]` on stdout, message on stderr"""
    ingest_inline(env, [("2026-10-01-wrap.md", dict(
        title="Wrap", attendees="Sam Okafor",
        items=["- [x] Sam to buy tokens", "- [ ] Everyone to review the plan"]))])
    res = env.followup("--all", "--json")
    assert res.code == 0, res.stderr
    assert is_empty_json_list(res.stdout), res.stdout
    assert "nothing to follow up" in res.stderr.lower()
    assert "nothing to follow up" not in res.stdout.lower()
    assert env.count("draft_requests") == 0
    assert gateway.call_count == 0


# --------------------------------------------------------------------------
# 4. Draft content
# --------------------------------------------------------------------------
def test_FUP_018_subject_count(env):
    """TC-FUP-018-01: subject is `Follow-up: your open action items (3)` for 2 overdue + 1 open"""
    env.ingest_set("KARAN-3")
    assert prep_one(env, "Karan")["subject"] == "Follow-up: your open action items (3)"


def test_FUP_019_first_name_only(env):
    """TC-FUP-019-01: the greeting uses the first name only"""
    sam = ingested(env)
    first_line = prep_one(sam, "Priya Nair")["body"].split("\n")[0]
    assert first_line == "Hi Priya,"
    assert "Nair" not in first_line


def test_FUP_019_hi_karan(env):
    """TC-FUP-019-02: Karan's body starts with exactly `Hi Karan,`"""
    sam = ingested(env)
    assert prep_one(sam, "Karan")["body"].split("\n")[0] == "Hi Karan,"


def test_FUP_020_section_order(env):
    """TC-FUP-020-01: sections are in order Overdue, Open, Please confirm; each item once"""
    sam = ingested(env)
    lines = prep_one(sam, "Priya Nair")["body"].split("\n")
    assert lines.index(H_OVERDUE) < lines.index(H_OPEN) < lines.index(H_CONFIRM)
    items = [ln for ln in lines if ln.startswith("- ")]
    assert len(items) == 7
    assert len(set(items)) == 7


def test_FUP_021_item_line_with_due(env):
    """TC-FUP-021-01: an item line has the exact format and no `by Thursday`"""
    sam = ingested(env)
    lines = prep_one(sam, "Priya Nair")["body"].split("\n")
    assert L_CHECKLIST in lines
    assert not [ln for ln in lines if "by Thursday" in ln]


def test_FUP_021_item_line_no_due(env):
    """TC-FUP-021-02: an item with no due date uses `(no due date)`"""
    sam = ingested(env)
    assert L_HIRING in prep_one(sam, "Priya Nair")["body"].split("\n")


def test_FUP_022_plain_text_neutral(env):
    """TC-FUP-022-01: the body is plain text with no HTML and no personal sign-off"""
    sam = ingested(env)
    payloads = prep(sam, "--all")
    assert payloads
    for p in payloads:
        body = p["body"]
        assert not re.search(r"</?[A-Za-z][^>]*>", body), p["owner"]
        assert body.rstrip("\n").split("\n")[-1] == "Thanks"


def test_FUP_023_to_from_people_file(env, gateway):
    """TC-FUP-023-01: To is the owner's people-file email and is stored in drafts.to_address"""
    people = env.root / "people.csv"
    people.write_bytes(b"name,email\nPriya Nair,priya.nair@example.com\n")
    from helpers.notes import SAMPLES
    assert env.ingest(SAMPLES, "--people", str(people)).code == 0
    flow = gateway.run_followup("Priya Nair")
    assert flow.payloads[0]["to"] == "priya.nair@example.com"
    assert gateway.calls[0].to == "priya.nair@example.com"
    assert drafts(env)[0]["to_address"] == "priya.nair@example.com"


def test_FUP_024_no_email_warning(env, gateway):
    """TC-FUP-024-01: a missing email still drafts with empty To and a stderr warning, exit 0"""
    sam = ingested(env)
    flow = gateway.run_followup("Priya Nair")
    assert gateway.call_count == 1
    assert gateway.calls[0].to == ""
    stderr = flow.prepare.stderr + "".join(r.stderr for r in flow.records)
    stdout = flow.prepare.stdout + "".join(r.stdout for r in flow.records)
    assert NO_EMAIL_WARNING in stderr
    assert "no email address" not in stdout
    assert drafts(sam)[0]["to_address"] is None
    assert flow.prepare.code == 0 and all(r.code == 0 for r in flow.records)


# --------------------------------------------------------------------------
# 5. Recording, re-runs and failures
# --------------------------------------------------------------------------
def test_FUP_025_drafts_and_items_recorded(env, gateway):
    """TC-FUP-025-01: recording writes one drafts row and 7 draft_items (3 overdue / 1 open / 3 confirm)"""
    sam = ingested(env)
    gateway.run_followup("Priya Nair")
    rows = drafts(sam)
    assert len(rows) == 1
    assert rows[0]["gmail_draft_id"] == "draft-001"
    assert rows[0]["created_at"]
    assert rows[0]["to_address"] is None
    assert section_counts(sam, rows[0]["id"]) == {"overdue": 3, "open": 1, "confirm": 3}


def test_FUP_026_rerun_new_draft(env, gateway):
    """TC-FUP-026-01: a re-run makes a second draft and never touches the first"""
    sam = ingested(env)
    gateway.run_followup("Priya Nair")
    gateway.run_followup("Priya Nair")
    assert gateway.call_count == 2
    assert gateway.operations_called == {"create_draft"}
    rows = drafts(sam)
    assert [r["owner"] for r in rows] == ["Priya Nair", "Priya Nair"]
    assert [r["gmail_draft_id"] for r in rows] == ["draft-001", "draft-002"]


def test_FUP_027_earlier_draft_notice(env, gateway):
    """TC-FUP-027-01: a second run prints a notice naming the earlier draft id on stderr only"""
    sam = ingested(env)
    gateway.run_followup("Priya Nair")
    first_created = drafts(sam)[0]["created_at"]
    _prepare, record, _payload = manual_flow(sam, gateway, "Priya Nair")
    assert record.code == 0, record.stderr
    pattern = re.compile(
        r"^notice: earlier draft for Priya Nair exists \(draft id draft-001, created "
        r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\); delete it in Gmail if stale$")
    found = [m for m in (pattern.match(ln) for ln in record.stderr.splitlines()) if m]
    assert len(found) == 1, record.stderr
    assert found[0].group(1) == first_created[:19]
    assert "draft-001" not in record.stdout


def test_FUP_027_no_notice_first_run(env, gateway):
    """TC-FUP-027-02: no notice is printed when no earlier draft exists"""
    sam = ingested(env)
    flow = gateway.run_followup("Priya Nair")
    stderr = flow.prepare.stderr + "".join(r.stderr for r in flow.records)
    assert flow.records
    assert "notice: earlier draft" not in stderr


def test_FUP_027_pending_no_notice(env):
    """TC-FUP-027-03: pending and failed requests never trigger the earlier-draft notice"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0                       # request 1, stays pending
    second = sam.followup("Priya Nair")                               # request 2
    assert second.code == 0
    failed = sam.followup("--failed", "2", "x")                       # request 2 -> failed
    assert failed.code == 1
    third = sam.followup("Priya Nair")                                # request 3
    assert third.code == 0
    assert "notice: draft request 1 for Priya Nair is still pending" in third.stderr
    assert "draft request 2" not in third.stderr
    record = sam.followup("--record", "3", "draft-003")
    assert record.code == 0, record.stderr
    assert "notice: earlier draft" not in record.stderr


def test_FUP_028_create_draft_failure_no_rows(env, gateway):
    """TC-FUP-028-01: a create_draft failure records nothing and calls no other gateway operation"""
    sam = ingested(env)
    flow = gateway.run_followup("Priya Nair", fail={"Priya Nair"}, reason="gateway error")
    assert flow.prepare.code == 0
    assert gateway.call_count == 1
    assert gateway.operations_called == {"create_draft"}
    assert len(flow.failures) == 1
    assert "Priya Nair" in flow.failures[0].stderr
    assert sam.count("drafts") == 0
    assert sam.count("draft_items") == 0


def test_FUP_029_created_line_stdout(env, gateway):
    """TC-FUP-029-01: the "draft created" line has the owner and draft id on stdout only"""
    sam = ingested(env)
    flow = gateway.run_followup("Priya Nair")
    assert len(flow.records) == 1
    assert "Draft created for Priya Nair (draft id draft-001)" in flow.records[0].stdout.splitlines()
    stderr = flow.prepare.stderr + flow.records[0].stderr
    assert "draft-001" not in stderr


# --------------------------------------------------------------------------
# 6. Never send
# --------------------------------------------------------------------------
def test_FUP_030_only_create_draft(env, gateway):
    """TC-FUP-030-01: after `--all` every recorded call is create_draft"""
    sam = ingested(env)
    gateway.run_followup("--all")
    assert gateway.call_count == 9
    assert all(call.operation == "create_draft" for call in gateway.calls)
    assert gateway.operations_called == {"create_draft"}


def test_FUP_031_gateway_ops_only_create_draft(gateway):
    """TC-FUP-031-01: the gateway interface exposes exactly create_draft"""
    assert FakeGateway.OPERATIONS == ("create_draft",)
    for name in (SEND_OP, REPLY_OP, FORWARD_OP, UPDATE_OP, TRASH_WORD + "_message",
                 TRASH_WORD + "_thread", "delete_draft"):
        assert not hasattr(gateway, name), name
    assert callable(gateway.create_draft)


def test_FUP_031_source_has_no_send_ops():
    """TC-FUP-031-02: src/ and sql/ never reference Gmail operations other than create_draft"""
    assert (ROOT / "src").is_dir()
    assert (ROOT / "sql").is_dir()
    underscored = [SEND_OP, UPDATE_OP, TRASH_WORD + "_message", TRASH_WORD + "_thread"]
    singles = [REPLY_OP, FORWARD_OP]
    pattern = re.compile(
        r"\b(?:" + "|".join(underscored) + r")\b"
        + r"|(?:\.|\bdef\s+|[\"'])(?:" + "|".join(singles) + r")(?:\(|[\"'])")
    hits = []
    for folder in (ROOT / "src", ROOT / "sql"):
        for path in folder.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix in (".pyc", ".db"):
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if pattern.search(line):
                    hits.append(f"{path.relative_to(ROOT)}:{number}")
    assert not hits, hits


def test_FUP_032_send_option_rejected(env, gateway):
    """TC-FUP-032-01: `followup ... --send` fails as an unknown option with no gateway call"""
    sam = ingested(env)
    res = sam.followup("Priya Nair", "--send")
    assert res.code == 2
    assert res.stderr.strip() != ""
    assert gateway.call_count == 0


def test_FUP_032_help_has_no_send(env):
    """TC-FUP-032-02: neither help text lists a send-like option or command"""
    for argv in (("--help",), ("followup", "--help")):
        res = env.cli(*argv)
        assert res.code == 0
        out = res.stdout + res.stderr
        assert out.strip() != ""
        assert not re.search(r"--(?:send|send-now|deliver)\b", out), out
        assert not re.search(r"(?m)^\s+(?:send|deliver)\b", out), out
        assert not re.search(r"[{,](?:send|deliver)[,}]", out), out


def test_FUP_033_no_fallback_send(env, gateway):
    """TC-FUP-033-01: after failures nothing but create_draft is ever called"""
    sam = ingested(env)
    flow = gateway.run_followup("--all", fail=set(ALL_OWNERS))
    assert gateway.call_count == 9
    assert len(flow.failures) == 9
    assert all(call.operation == "create_draft" for call in gateway.calls)
    assert gateway.operations_called == {"create_draft"}
    assert sam.count("drafts") == 0


# --------------------------------------------------------------------------
# 8. Confirm-only owners, subject count, sections, exact text
# --------------------------------------------------------------------------
def test_FUP_034_confirm_only_draft(env, gateway):
    """TC-FUP-034-01: a confirm-only owner gets a draft with only the Please-confirm section"""
    env.ingest_set("CONFIRM-ONLY")
    flow = gateway.run_followup("Priya Shah")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert gateway.call_count == 1
    assert gateway.calls[0].subject == CONFIRM_SUBJECT
    assert gateway.calls[0].body == CONFIRM_BODY
    rows = drafts(env)
    assert len(rows) == 1
    assert section_counts(env, rows[0]["id"]) == {"confirm": 1}
    assert all(r.code == 0 for r in flow.records)


def test_FUP_034_confirm_only_other_candidate(env, gateway):
    """TC-FUP-034-02: the other candidate also gets the same confirm-only draft"""
    env.ingest_set("CONFIRM-ONLY")
    flow = gateway.run_followup("Priya Nair")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert "Nothing to follow up" not in flow.prepare.stdout + flow.prepare.stderr
    assert gateway.call_count == 1
    assert gateway.calls[0].subject == CONFIRM_SUBJECT
    assert gateway.calls[0].body == CONFIRM_BODY
    assert all(r.code == 0 for r in flow.records)


def test_FUP_035_all_includes_confirm_only(env, gateway):
    """TC-FUP-035-01: `--all` includes confirm-only owners in name order"""
    env.ingest_set("CONFIRM-ONLY")
    flow = gateway.run_followup("--all")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert [p["owner"] for p in flow.payloads] == ["Priya Nair", "Priya Shah"]
    assert gateway.call_count == 2
    assert all(c.subject == CONFIRM_SUBJECT for c in gateway.calls)
    rows = drafts(env)
    assert [r["owner"] for r in rows] == ["Priya Nair", "Priya Shah"]
    for row in rows:
        assert section_counts(env, row["id"]) == {"confirm": 1}
    assert all(r.code == 0 for r in flow.records)


def test_FUP_036_n_counts_all_sections(env, gateway):
    """TC-FUP-036-01: N equals 7 and equals the draft_items count"""
    sam = ingested(env)
    gateway.run_followup("Priya Nair")
    assert gateway.calls[0].subject == PRIYA_SUBJECT
    assert sam.count("draft_items") == 7
    assert len([ln for ln in gateway.calls[0].body.split("\n") if ln.startswith("- ")]) == 7


def test_FUP_036_n_confirm_only_is_one(env):
    """TC-FUP-036-02: N is 1 for 0 overdue, 0 open, 1 confirm"""
    env.ingest_set("CONFIRM-ONLY")
    assert prep_one(env, "Priya Shah")["subject"].endswith("(1)")


def test_FUP_037_no_confirm_heading(env):
    """TC-FUP-037-01: a person with no ambiguous items has no confirm heading"""
    sam = ingested(env)
    lines = prep_one(sam, "Meera")["body"].split("\n")
    assert H_OVERDUE in lines
    assert H_OPEN in lines
    assert H_CONFIRM not in lines


def test_FUP_037_confirm_only_no_other_headings(env):
    """TC-FUP-037-02: a confirm-only body has no Overdue or Open line"""
    env.ingest_set("CONFIRM-ONLY")
    lines = prep_one(env, "Priya Shah")["body"].split("\n")
    assert H_OVERDUE not in lines
    assert H_OPEN not in lines


def test_FUP_037_no_placeholder(env):
    """TC-FUP-037-03: an empty section leaves no placeholder such as `none`"""
    env.ingest_set("KARAN-3")
    lines = prep_one(env, "Karan")["body"].split("\n")
    assert H_CONFIRM not in lines
    assert not [ln for ln in lines if ln.strip().lower().lstrip("- ") == "none"]


def test_FUP_038_intro_line(env):
    """TC-FUP-038-01: body line 2 is empty and line 3 is the intro sentence"""
    sam = ingested(env)
    payloads = prep(sam, "--all")
    assert len(payloads) == 9
    for p in payloads:
        lines = p["body"].split("\n")
        assert lines[1] == "", p["owner"]
        assert lines[2] == INTRO, p["owner"]


def test_FUP_039_signoff(env):
    """TC-FUP-039-01: the last body line is exactly `Thanks` with nothing after"""
    sam = ingested(env)
    other = fresh_env(env)
    other.ingest_set("CONFIRM-ONLY")
    bodies = [prep_one(sam, "Priya Nair")["body"], prep_one(other, "Priya Shah")["body"]]
    for body in bodies:
        non_empty = [ln for ln in body.split("\n") if ln.strip()]
        assert non_empty[-1] == "Thanks"
        assert body.rstrip().endswith("Thanks")


def test_FUP_040_body_layout_priya(env):
    """TC-FUP-040-01: Priya Nair's body equals the section 7 draft exactly"""
    sam = ingested(env)
    assert prep_one(sam, "Priya Nair")["body"] == PRIYA_BODY


def test_FUP_040_body_layout_confirm_only(env):
    """TC-FUP-040-02: the confirm-only body layout matches the AC-FUP-034.1 text"""
    env.ingest_set("CONFIRM-ONLY")
    assert prep_one(env, "Priya Shah")["body"] == CONFIRM_BODY


def test_FUP_041_newest_source_shown(env):
    """TC-FUP-041-01: a merged item shows the newest source meeting"""
    sam = ingested(env)
    assert L_RENEWAL in prep_one(sam, "Priya Nair")["body"].split("\n")


def test_FUP_041_same_date_filename_tiebreak(env):
    """TC-FUP-041-02: with two newest notes on one date the filename that sorts first is shown"""
    env.ingest_set("SAME-DATE")
    lines = prep_one(env, "Karan")["body"].split("\n")
    assert "- file the expense report (no due date) - from Alpha sync, 2026-10-01" in lines


def test_FUP_042_overdue_order(env):
    """TC-FUP-042-01: Overdue items sort by due date then item id"""
    sam = ingested(env)
    sections = parse_sections(prep_one(sam, "Priya Nair")["body"])
    assert sections[H_OVERDUE] == [L_RENEWAL, L_ROADMAP, L_CHECKLIST]


def test_FUP_042_confirm_order_no_due_last(env):
    """TC-FUP-042-02: Please-confirm items sort by due date with no-due-date last"""
    sam = ingested(env)
    sections = parse_sections(prep_one(sam, "Priya Nair")["body"])
    assert sections[H_CONFIRM] == [L_CUTOVER, L_GONOGO, L_HIRING]


def test_FUP_043_ascii_only(env):
    """TC-FUP-043-01: the subject and body of the worked example are all ASCII"""
    sam = ingested(env)
    payload = prep_one(sam, "Priya Nair")
    assert payload["subject"].isascii()
    assert payload["body"].isascii()
    assert all(ord(ch) < 128 for ch in payload["subject"] + payload["body"])
    assert payload["subject"] == PRIYA_SUBJECT


def test_FUP_044_all_name_order(env, gateway):
    """TC-FUP-044-01: `--all` processes owners in ascending full-name order"""
    sam = ingested(env)
    flow = gateway.run_followup("--all")
    assert [p["owner"] for p in flow.payloads] == ALL_OWNERS
    ids = [p["request_id"] for p in flow.payloads]
    assert ids == sorted(ids)
    assert [c.body.split("\n")[0] for c in gateway.calls] == [
        "Hi " + name.split()[0] + "," for name in ALL_OWNERS]
    assert [r["owner"] for r in drafts(sam)] == ALL_OWNERS
    created = [ln for rec in flow.records for ln in made_lines(rec.stdout, "Draft created for ")]
    assert [re.match(r"Draft created for (.+) \(draft id ", ln).group(1) for ln in created] == ALL_OWNERS
    # the prepare-phase stdout lines (no --json) follow the same order
    other = fresh_env(env)
    other.ingest_samples()
    res = other.followup("--all")
    assert res.code == 0, res.stderr
    prepared = re.findall(r"(?m)^Draft prepared for (.+) \(request \d+\)$", res.stdout)
    assert prepared == ALL_OWNERS


def test_FUP_045_single_failure_exit1(env, gateway):
    """TC-FUP-045-01: a single-owner create_draft failure gives an error naming the owner and exit 1"""
    sam = ingested(env)
    flow = gateway.run_followup("Priya Nair", fail={"Priya Nair"}, reason="gateway error")
    assert len(flow.failures) == 1
    failure = flow.failures[0]
    assert failure.code == 1
    assert "failed to create drafts for: Priya Nair (gateway error)" in failure.stderr
    assert "Draft created" not in failure.stdout
    assert sam.count("drafts") == 0
    assert sam.count("draft_items") == 0


def test_FUP_046_all_partial_failure(env, gateway):
    """TC-FUP-046-01: `--all` continues past one failure, reports it and exits 1"""
    sam = ingested(env)
    flow = gateway.run_followup("--all", fail={"Karan Joshi"})
    assert flow.prepare.code == 0
    assert [p["owner"] for p in flow.payloads] == ALL_OWNERS
    assert gateway.call_count == 9
    assert gateway.calls[-1].body.startswith("Hi Sam,")
    rows = drafts(sam)
    assert len(rows) == 8
    assert "Karan Joshi" not in [r["owner"] for r in rows]
    assert all(r.code == 0 for r in flow.records)
    created = [ln for rec in flow.records for ln in made_lines(rec.stdout, "Draft created for ")]
    assert len(created) == 8
    assert len(flow.failures) == 1
    assert flow.failures[0].code == 1
    assert "failed to create drafts for: Karan Joshi" in flow.failures[0].stderr


def test_FUP_046_all_total_failure(env, gateway):
    """TC-FUP-046-02: when every call fails all owners are listed and exit is 1"""
    sam = ingested(env)
    flow = gateway.run_followup("--all", fail=set(ALL_OWNERS))
    assert gateway.call_count == 9
    assert sam.count("drafts") == 0
    assert len(flow.failures) == 9
    assert all(f.code == 1 for f in flow.failures)
    stderr = "".join(f.stderr for f in flow.failures)
    for owner in ALL_OWNERS:
        assert owner in stderr


def test_FUP_046_no_other_ops(env, gateway):
    """TC-FUP-046-03: after partial and total failures the fake saw only create_draft"""
    sam = ingested(env)
    gateway.run_followup("--all", fail={"Karan Joshi"})
    gateway.run_followup("--all", fail=set(ALL_OWNERS))
    assert gateway.call_count == 18
    assert gateway.operations_called == {"create_draft"}


def test_FUP_047_case_insensitive_full_name(env):
    """TC-FUP-047-01: a lower-case full name matches and gives the identical draft"""
    sam = ingested(env)
    lower = prep_one(sam, "priya nair")
    other = fresh_env(env)
    other.ingest_samples()
    exact = prep_one(other, "Priya Nair")
    assert lower["owner"] == exact["owner"] == "Priya Nair"
    assert lower["subject"] == exact["subject"]
    assert lower["body"] == exact["body"]


def test_FUP_047_case_insensitive_first_name(env, gateway):
    """TC-FUP-047-02: `KARAN` matches Karan Joshi"""
    sam = ingested(env)
    gateway.run_followup("KARAN")
    assert [r["owner"] for r in drafts(sam)] == ["Karan Joshi"]


def test_FUP_047_mixed_case_ambiguous(env, gateway):
    """TC-FUP-047-03: `pRiYa` is still an ambiguous first name"""
    sam = ingested(env)
    res = sam.followup("pRiYa")
    assert res.code == 1
    assert "Priya Nair" in res.stderr and "Priya Shah" in res.stderr
    assert gateway.call_count == 0


def test_FUP_048_name_initial_period(env):
    """TC-FUP-048-01: `Priya N.` selects Priya Nair"""
    sam = ingested(env)
    assert prep_one(sam, "Priya N.")["owner"] == "Priya Nair"


def test_FUP_048_initial_lowercase(env):
    """TC-FUP-048-02: `priya s.` selects Priya Shah case-insensitively"""
    sam = ingested(env)
    assert prep_one(sam, "priya s.")["owner"] == "Priya Shah"


def test_FUP_048_initial_no_period(env):
    """TC-FUP-048-03: the initial without a period (`Rahul V`) selects Rahul Verma"""
    sam = ingested(env)
    assert prep_one(sam, "Rahul V")["owner"] == "Rahul Verma"


def test_FUP_048_initial_no_match(env, gateway):
    """TC-FUP-048-04: an initial matching nobody (`Priya K.`) is an unknown person"""
    sam = ingested(env)
    res = sam.followup("Priya K.")
    assert res.code == 1
    assert "unknown person: Priya K." in res.stderr
    assert gateway.call_count == 0


def test_FUP_049_surname_unknown(env, gateway):
    """TC-FUP-049-01: a surname alone is an unknown person"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup("Nair")
    assert res.code == 1
    assert "unknown person: Nair" in res.stderr
    assert gateway.call_count == 0
    assert sam.dump() == before


def test_FUP_050_missing_db_option(env, gateway, monkeypatch):
    """TC-FUP-050-01: a missing --db file gives the no-database error and is not created"""
    empty = env.folder("emptydir")
    monkeypatch.chdir(empty)
    res = env.cli("followup", "Priya Nair", "--db", "missing.db", db=False)
    assert res.code == 1
    assert "no database found; run 'actiontrack ingest <folder>' first" in res.stderr
    assert gateway.call_count == 0
    assert not (empty / "missing.db").exists()


def test_FUP_050_missing_default_db(env, gateway, monkeypatch):
    """TC-FUP-050-02: a missing default actiontrack.db gives the same error with --all"""
    empty = env.folder("emptydir")
    monkeypatch.chdir(empty)
    res = env.cli("followup", "--all", db=False)
    assert res.code == 1
    assert "no database found; run 'actiontrack ingest <folder>' first" in res.stderr
    assert gateway.call_count == 0
    assert not (empty / "actiontrack.db").exists()
    assert list(empty.iterdir()) == []


def test_FUP_051_send_usage_error(env, gateway):
    """TC-FUP-051-01: `--send` is a usage error exit 2 with no rows"""
    sam = ingested(env)
    before = sam.dump()
    res = sam.followup("Priya Nair", "--send")
    assert res.code == 2
    assert res.stderr.strip() != ""
    assert gateway.call_count == 0
    assert sam.dump() == before


def test_FUP_051_send_now_all(env, gateway):
    """TC-FUP-051-02: `--send-now` with `--all` is exit 2"""
    sam = ingested(env)
    res = sam.followup("--all", "--send-now")
    assert res.code == 2
    assert gateway.call_count == 0


def test_FUP_052_today_invalid_month(env, gateway):
    """TC-FUP-052-01: `--today 2026-13-01` (month 13) is exit 2"""
    sam = ingested(env)
    res = sam.followup("Priya Nair", today="2026-13-01")
    assert res.code == 2
    assert res.stderr.strip() != ""
    assert gateway.call_count == 0


def test_FUP_052_today_wrong_format(env, gateway):
    """TC-FUP-052-02: `--today 15/10/2026` (wrong format) is exit 2"""
    sam = ingested(env)
    res = sam.followup("--all", today="15/10/2026")
    assert res.code == 2
    assert gateway.call_count == 0


def test_FUP_052_today_nonexistent_day(env, gateway):
    """TC-FUP-052-03: a well-formed but non-existent date `2026-02-30` is exit 2"""
    sam = ingested(env)
    res = sam.followup("Priya Nair", today="2026-02-30")
    assert res.code == 2
    assert gateway.call_count == 0


def test_FUP_053_stream_separation(env, gateway):
    """TC-FUP-053-01: "draft created" goes to stdout; warning and notice go to stderr only"""
    sam = ingested(env)
    gateway.run_followup("Priya Nair")                       # the earlier recorded draft
    prepare, record, _payload = manual_flow(sam, gateway, "Priya Nair")
    stdout = prepare.stdout + record.stdout
    stderr = prepare.stderr + record.stderr
    assert "Draft created for Priya Nair (draft id draft-002)" in record.stdout.splitlines()
    assert "no email address" not in stdout
    assert "notice: earlier draft" not in stdout
    assert "no email address for Priya Nair" in stderr
    assert "notice: earlier draft for Priya Nair exists" in stderr
    assert "Draft created" not in stderr


def test_FUP_054_message_body_bytes(env, gateway):
    """TC-FUP-054-01: the stdout line is exact and the body keeps the em dash, LF endings, one final LF"""
    ingest_inline(env, [("2026-10-01-mail.md", dict(
        title="Mail check", date="2026-10-01", attendees="Sam Okafor",
        items=["- [ ] Sam to cut cloud costs by 10% — proposal"]))])
    flow = gateway.run_followup("Sam Okafor")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert gateway.call_count == 1
    assert flow.records[0].stdout.strip() == "Draft created for Sam Okafor (draft id draft-001)"
    body = gateway.calls[0].body
    assert "—" in body
    assert "cut cloud costs by 10% — proposal" in body
    assert "\r" not in body
    assert body.endswith("Thanks\n")
    assert not body.endswith("Thanks\n\n")


def test_FUP_054_single_attempt_failed_line(env, gateway):
    """TC-FUP-054-02: a failure in `--all` gives one attempt per owner and `failed to create drafts for:` lines"""
    sam = ingested(env)
    flow = gateway.run_followup("--all", fail={"Karan Joshi", "Lena Fischer"})
    assert gateway.call_count == 9
    names = [c.body.split("\n")[0] for c in gateway.calls]
    assert len(set(names)) == 9
    assert len(flow.failures) == 2
    assert all(f.code == 1 for f in flow.failures)
    stderr = "".join(f.stderr for f in flow.failures)
    assert "failed to create drafts for: Karan Joshi" in stderr
    assert "failed to create drafts for: Lena Fischer" in stderr


def test_FUP_054_error_precedence(env, monkeypatch):
    """TC-FUP-054-03: error precedence is usage (2) before missing DB (1) before name lookup (1)"""
    empty = env.folder("emptydir")
    monkeypatch.chdir(empty)
    usage = env.cli("--db", "missing.db", "followup", "Zoe", "--send", db=False)
    assert usage.code == 2
    no_db = env.cli("--db", "missing.db", "followup", "Zoe", db=False)
    assert no_db.code == 1
    assert "no database found; run 'actiontrack ingest <folder>' first" in no_db.stderr
    assert "unknown person" not in no_db.stderr
    env.ingest_samples()
    unknown = env.followup("Zoe")
    assert unknown.code == 1
    assert "unknown person: Zoe" in unknown.stderr


# --------------------------------------------------------------------------
# 9. Two-phase draft creation
# --------------------------------------------------------------------------
def test_FUP_055_prepare_pending_request(env, gateway):
    """TC-FUP-055-01: prepare stores one pending request with the exact body and makes no Gmail call"""
    sam = ingested(env)
    res = sam.followup("Priya Nair")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "Draft prepared for Priya Nair (request 1)"
    rows = requests(sam)
    assert len(rows) == 1
    assert rows[0]["owner"] == "Priya Nair"
    assert rows[0]["status"] == "pending"
    assert rows[0]["body"] == PRIYA_BODY
    assert rows[0]["subject"] == PRIYA_SUBJECT
    assert sam.count("drafts") == 0
    assert gateway.call_count == 0


def test_FUP_055_second_prepare_pending_notice(env, gateway):
    """TC-FUP-055-02: a second prepare creates a new request, keeps the old pending and prints a notice"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    res = sam.followup("Priya Nair")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "Draft prepared for Priya Nair (request 2)"
    assert "notice: draft request 1 for Priya Nair is still pending" in res.stderr
    assert [(r["id"], r["status"]) for r in requests(sam)] == [(1, "pending"), (2, "pending")]
    assert gateway.call_count == 0


def test_FUP_056_json_payload(env):
    """TC-FUP-056-01: `--json` prints a one-element array with the five keys and warns on stderr"""
    sam = ingested(env)
    res = sam.followup("Priya Nair", "--json")
    assert res.code == 0, res.stderr
    payloads = json.loads(res.stdout)
    assert isinstance(payloads, list) and len(payloads) == 1
    payload = payloads[0]
    assert set(payload) == {"request_id", "owner", "to", "subject", "body"}
    assert payload["owner"] == "Priya Nair"
    assert payload["to"] == ""
    assert payload["subject"] == PRIYA_SUBJECT
    assert payload["request_id"] == requests(sam)[0]["id"]
    assert NO_EMAIL_WARNING in res.stderr


def test_FUP_057_record_pending_to_created(env):
    """TC-FUP-057-01: `--record` on a pending request writes drafts and draft_items, marks it created"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    res = sam.followup("--record", "1", "r-abc123")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "Draft created for Priya Nair (draft id r-abc123)"
    rows = drafts(sam)
    assert len(rows) == 1
    assert rows[0]["gmail_draft_id"] == "r-abc123"
    assert sum(section_counts(sam, rows[0]["id"]).values()) == 7
    assert requests(sam)[0]["status"] == "created"


def test_FUP_058_failed_pending_to_failed(env):
    """TC-FUP-058-01: `--failed` on a pending request marks it failed, writes no rows, exit 1"""
    sam = ingested(env)
    payloads = prep(sam, "--all")
    lena = [p for p in payloads if p["owner"] == "Lena Fischer"]
    assert len(lena) == 1
    rid = lena[0]["request_id"]
    res = sam.followup("--failed", str(rid), "connector unavailable")
    assert res.code == 1
    assert "failed to create drafts for: Lena Fischer (connector unavailable)" in res.stderr
    status = {r["id"]: r["status"] for r in requests(sam)}
    assert status[rid] == "failed"
    assert not [r for r in drafts(sam) if r["owner"] == "Lena Fischer"]
    assert sam.count("drafts") == 0


def test_FUP_059_record_on_created_rejected(env):
    """TC-FUP-059-01: `--record` on a created request is refused and changes nothing"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    assert sam.followup("--record", "1", "r-first").code == 0
    res = sam.followup("--record", "1", "r-other")
    assert res.code == 1
    assert res.stderr.strip() == "draft request 1 is already created"
    rows = drafts(sam)
    assert len(rows) == 1
    assert rows[0]["gmail_draft_id"] == "r-first"


def test_FUP_059_failed_on_created_rejected(env):
    """TC-FUP-059-02: `--failed` on a created request is refused and the status stays created"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    assert sam.followup("--record", "1", "r-first").code == 0
    res = sam.followup("--failed", "1", "late error")
    assert res.code == 1
    assert res.stderr.strip() == "draft request 1 is already created"
    assert requests(sam)[0]["status"] == "created"
    assert len(drafts(sam)) == 1


def test_FUP_059_record_on_failed_rejected(env):
    """TC-FUP-059-03: `--record` on a failed request is refused and writes no draft"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    assert sam.followup("--failed", "1", "gone").code == 1
    res = sam.followup("--record", "1", "r-late")
    assert res.code == 1
    assert res.stderr.strip() == "draft request 1 is already failed"
    assert sam.count("drafts") == 0
    assert requests(sam)[0]["status"] == "failed"


def test_FUP_059_failed_on_failed_rejected(env):
    """TC-FUP-059-04: `--failed` on an already failed request is refused"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    assert sam.followup("--failed", "1", "gone").code == 1
    before = sam.dump()
    res = sam.followup("--failed", "1", "again")
    assert res.code == 1
    assert res.stderr.strip() == "draft request 1 is already failed"
    assert sam.dump() == before


def test_FUP_059_unknown_request_id(env):
    """TC-FUP-059-05: an unknown request id gives `unknown draft request: 99` for both modes"""
    sam = ingested(env)
    before = sam.dump()
    rec = sam.followup("--record", "99", "r-x")
    fail = sam.followup("--failed", "99", "x")
    for res in (rec, fail):
        assert res.code == 1
        assert res.stderr.strip() == "unknown draft request: 99"
    assert sam.dump() == before


def test_FUP_059_request_id_zero(env):
    """TC-FUP-059-06: request id `0` is treated as unknown"""
    sam = ingested(env)
    res = sam.followup("--record", "0", "r-x")
    assert res.code == 1
    assert "unknown draft request: 0" in res.stderr


def test_FUP_060_all_with_record(env):
    """TC-FUP-060-01: `--all` with `--record` is a usage error exit 2 and changes nothing"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    before = sam.dump()
    res = sam.followup("--all", "--record", "1", "r-x")
    assert res.code == 2
    assert sam.dump() == before


def test_FUP_060_owner_with_record(env):
    """TC-FUP-060-02: `<owner>` with `--record` is a usage error exit 2"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    before = sam.dump()
    res = sam.followup("Priya Nair", "--record", "1", "r-x")
    assert res.code == 2
    assert sam.dump() == before


def test_FUP_060_record_one_value(env):
    """TC-FUP-060-03: `--record` with one value is a usage error exit 2"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    before = sam.dump()
    res = sam.followup("--record", "1")
    assert res.code == 2
    assert sam.dump() == before


def test_FUP_060_failed_one_value(env):
    """TC-FUP-060-04: `--failed` with one value is a usage error exit 2"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    res = sam.followup("--failed", "1")
    assert res.code == 2
    assert requests(sam)[0]["status"] == "pending"


def test_FUP_060_record_three_values(env):
    """TC-FUP-060-05: `--record` with three values is a usage error exit 2"""
    sam = ingested(env)
    assert sam.followup("Priya Nair").code == 0
    before = sam.dump()
    res = sam.followup("--record", "1", "r-x", "extra")
    assert res.code == 2
    assert sam.dump() == before


def test_FUP_060_record_and_failed_before_db(env, monkeypatch):
    """TC-FUP-060-06: `--record` and `--failed` together is a usage error, checked before the database"""
    empty = env.folder("emptydir")
    monkeypatch.chdir(empty)
    res = env.cli("followup", "--record", "1", "a", "--failed", "2", "b", "--db", "missing.db", db=False)
    assert res.code == 2
    assert not (empty / "missing.db").exists()


def test_FUP_061_skill_contents():
    """TC-FUP-061-01: SKILL.md references create_draft, --json, --record, --failed and no other Gmail tool"""
    assert SKILL.is_file(), f"missing skill file: {SKILL}"
    text = SKILL.read_text(encoding="utf-8")
    for required in ("create_draft", "--json", "--record", "--failed"):
        assert required in text, required
    for forbidden in (SEND_OP, REPLY_OP, FORWARD_OP, UPDATE_OP, TRASH_WORD):
        assert forbidden not in text, forbidden


def test_FUP_061_skill_once_per_payload():
    """TC-FUP-061-02: SKILL.md states a single create_draft per payload with no retry"""
    assert SKILL.is_file(), f"missing skill file: {SKILL}"
    text = SKILL.read_text(encoding="utf-8")
    lower = text.lower()
    assert "create_draft" in text
    assert re.search(r"exactly once|once per|one call per|a single call|only once", lower), "no once-per-payload rule"
    assert "retry" in lower or "retries" in lower, "no no-retry rule"
    assert "--failed" in text
    other_tools = {t for t in re.findall(r"mcp__[\w-]+__(\w+)", text)} - {"create_draft"}
    assert not other_tools, other_tools
    for forbidden in (SEND_OP, REPLY_OP, FORWARD_OP, UPDATE_OP, TRASH_WORD):
        assert forbidden not in text, forbidden
