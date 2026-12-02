"""Shared pytest fixtures (T-SET-06).

* ``env``       - temp workspace: ``env.cli(...)``, ``env.ingest(...)``, SQLite reads.
* ``frozen_clock`` - pins ``actiontrack.clock.now()`` (audit timestamps only).
* ``gateway``   - FakeGateway playing Claude's part (T-SET-07).
* ``notes_dir`` - the read-only sample folder ``tests/fixtures/notes``.

Rules: "today" is always injected with ``--today``; Gmail only through
FakeGateway; sample notes are never edited (copy them first).
"""

from __future__ import annotations

import pytest

from actiontrack import clock
from helpers.env import Env
from helpers.notes import SAMPLES


@pytest.fixture
def env(tmp_path) -> Env:
    return Env(tmp_path)


@pytest.fixture
def notes_dir():
    return SAMPLES


@pytest.fixture
def frozen_clock(monkeypatch):
    """Freeze the audit clock; modules must call ``clock.now()`` via the module."""
    state = {"value": "2026-10-15T12:00:00"}
    monkeypatch.setattr(clock, "now", lambda: state["value"])
    return state


@pytest.fixture
def gateway(env):
    from helpers.fake_gateway import FakeGateway

    return FakeGateway(env)
