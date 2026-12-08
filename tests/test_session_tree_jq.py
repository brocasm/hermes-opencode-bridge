"""Tests for scripts/session_tree.jq — the tree resolver behind scripts/form_sweep.sh.

The resolver is the safety boundary: a pilot must sweep only its OWN project's sessions. Sweeping
every session wakes on another project's gate and can answer a question that belongs to another run
(observed 2026-12-08: a 148-minute-old smoke-test form was the first hit of an unscoped sweep).

These tests need the `jq` binary; they skip cleanly when it is absent.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

JQ = shutil.which("jq")
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "session_tree.jq"

pytestmark = pytest.mark.skipif(JQ is None or not SCRIPT.is_file(), reason="jq or resolver missing")

NOW = 1_800_000_000_000
DAY_MS = 24 * 3600 * 1000


def sessions() -> dict:
    """Two independent projects: A (3 levels deep) and B (one child), plus an orphan."""
    def s(sid, parent, age_ms=60_000):
        return {"id": sid, "parentID": parent, "time": {"updated": NOW - age_ms}}

    return {
        "data": [
            s("ses_rootA", None, 0),
            s("ses_childA", "ses_rootA", 120_000),
            s("ses_grandA", "ses_childA", 180_000),
            s("ses_rootB", None, 0),
            s("ses_childB", "ses_rootB", 60_000),
            s("ses_orphan", None, 60_000),
        ]
    }


def run_resolver(payload: dict, root: str, max_age_ms: int = DAY_MS) -> set[str]:
    out = subprocess.run(
        [JQ, "-r", "-f", str(SCRIPT),
         "--arg", "root", root,
         "--argjson", "now", str(NOW),
         "--argjson", "max_age_ms", str(max_age_ms)],
        input=json.dumps(payload), capture_output=True, text=True, check=True,
    ).stdout
    return {line.split("\t")[0] for line in out.splitlines() if line.strip()}


def test_returns_descendants_recursively():
    ids = run_resolver(sessions(), "ses_rootA")
    assert ids == {"ses_childA", "ses_grandA"}, "must follow the parentID chain past the first level"


def test_excludes_the_root_itself():
    # The root is covered by the SSE watch; sweeping it here would double-wake the pilot.
    assert "ses_rootA" not in run_resolver(sessions(), "ses_rootA")


def test_excludes_another_project_entirely():
    ids = run_resolver(sessions(), "ses_rootA")
    assert ids.isdisjoint({"ses_rootB", "ses_childB", "ses_orphan"})


def test_other_project_sees_only_its_own_child():
    assert run_resolver(sessions(), "ses_rootB") == {"ses_childB"}


def test_age_filter_drops_stale_sessions():
    ids = run_resolver(sessions(), "ses_rootA", max_age_ms=150_000)
    assert ids == {"ses_childA"}, "grandchild is 180s old, older than the 150s window"


def test_unknown_root_yields_nothing():
    assert run_resolver(sessions(), "ses_does_not_exist") == set()


def test_tolerates_missing_parent_id_and_updated():
    payload = {"data": [{"id": "ses_rootC"}, {"id": "ses_childC", "parentID": "ses_rootC"}]}
    assert run_resolver(payload, "ses_rootC") == {"ses_childC"}
