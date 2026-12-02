"""FakeGateway: the test double that plays Claude's part in the two-phase followup.

Real flow (plan.md section 5): ``followup <owner>|--all --json`` prepares
payloads; Claude calls Gmail ``create_draft`` once per payload, then runs
``followup --record <request_id> <gmail_draft_id>`` or
``followup --failed <request_id> "<reason>"``.

This fake does the same without any network: it exposes **one** Gmail
operation, ``create_draft``, logs every call, and has no send, reply, forward,
update or trash method (tests assert that).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from helpers.cli import CliResult


class GatewayError(Exception):
    """Raised by the fake ``create_draft`` when configured to fail."""


@dataclass
class Call:
    operation: str
    to: str
    subject: str
    body: str


@dataclass
class FlowResult:
    prepare: CliResult
    payloads: list[dict]
    draft_ids: dict[int, str] = field(default_factory=dict)   # request_id -> gmail id
    records: list[CliResult] = field(default_factory=list)    # results of --record
    failures: list[CliResult] = field(default_factory=list)   # results of --failed


class FakeGateway:
    OPERATIONS = ("create_draft",)

    def __init__(self, env):
        self.env = env
        self.calls: list[Call] = []
        self._counter = 0
        self.fail_owners: set[str] = set()
        self.fail_reason = "connector unavailable"

    # --- the one Gmail operation ----------------------------------------
    def create_draft(self, to: str, subject: str, body: str, owner: str | None = None) -> str:
        """Log the call and return ``draft-001``, ``draft-002``, ... or raise."""
        self.calls.append(Call("create_draft", to, subject, body))
        if owner is not None and owner in self.fail_owners:
            raise GatewayError(self.fail_reason)
        self._counter += 1
        return f"draft-{self._counter:03d}"

    # --- inspection ------------------------------------------------------
    @property
    def operations_called(self) -> set[str]:
        return {c.operation for c in self.calls}

    @property
    def call_count(self) -> int:
        return len(self.calls)

    # --- Claude's part -----------------------------------------------------
    def run_followup(self, *args: str, fail: set[str] | None = None,
                     reason: str | None = None, today: str | None = ...) -> FlowResult:
        """F-flow: prepare with ``--json``, then create + record (or fail) per payload.

        ``fail`` is a set of owner full names whose ``create_draft`` raises; their
        requests get ``--failed``. The prepare call must succeed (exit 0).
        """
        if fail is not None:
            self.fail_owners = set(fail)
        if reason is not None:
            self.fail_reason = reason
        prepare = self.env.followup(*args, "--json", today=today)
        flow = FlowResult(prepare=prepare, payloads=[])
        if prepare.code != 0 or not prepare.stdout.strip():
            return flow
        flow.payloads = json.loads(prepare.stdout)
        for payload in flow.payloads:
            request_id = payload["request_id"]
            try:
                gmail_id = self.create_draft(
                    payload["to"], payload["subject"], payload["body"], owner=payload["owner"])
            except GatewayError as exc:
                flow.failures.append(
                    self.env.followup("--failed", str(request_id), str(exc), today=today))
                continue
            flow.draft_ids[request_id] = gmail_id
            flow.records.append(
                self.env.followup("--record", str(request_id), gmail_id, today=today))
        return flow
