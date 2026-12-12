"""Offline tests for plugin/session_state.py (WAKE-13, phase 13).

The single terminal predicate consumed by BOTH classifiers
(watcher._session_done and tools._api_session_status). The module under
test is pure stdlib — zero I/O, zero clock reads (D-01) — so these tests
need no fixtures beyond the repo-first plugin import.
"""
import sys
from pathlib import Path

# Plugin source lives in the repo (plugin/) and is the source of truth;
# import repo-first so tests always exercise the committed code (same
# discipline as tests/test_watcher.py).
REPO_PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin"
INSTALLED_PLUGIN_DIR = Path.home() / ".hermes" / "plugins" / "hermes-opencode-bridge"
PLUGIN_DIR = REPO_PLUGIN_DIR if REPO_PLUGIN_DIR.is_dir() else INSTALLED_PLUGIN_DIR
sys.path.insert(0, str(PLUGIN_DIR))

import pytest  # noqa: E402


def test_w13_predicate_smoke():
    """W13-1 smoke (T1): strict idle > busy; equal, stale, never-ran and
    garbage inputs are never terminal."""
    import session_state

    # idle strictly after busy -> terminal
    assert session_state.is_terminal({"time": {"idle": 5, "busy": 3}}) is True
    # equal timestamps -> never terminal (R5)
    assert session_state.is_terminal({"time": {"idle": 5, "busy": 5}}) is False
    # stale pre-re-prompt idle (idle predates the latest busy) -> never terminal
    assert session_state.is_terminal({"time": {"idle": 3, "busy": 5}}) is False
    # never ran (only created) -> never terminal (R5)
    assert session_state.is_terminal({"time": {"created": 1}}) is False
    # garbage shapes -> never terminal, never raises
    assert session_state.is_terminal(None) is False
    assert session_state.is_terminal({}) is False
    assert session_state.is_terminal({"time": "x"}) is False


# The ten W13-1 matrix cases shared by the matrix and the divergence tests.
# (session, expected_terminal) — outcome is informational per the OQ2
# permissive reading: it corroborates but never gates terminality.
_MATRIX_CASES = [
    pytest.param({"time": {"idle": 5, "busy": 3}}, True, id="idle_gt_busy"),
    pytest.param({"time": {"idle": 5, "busy": 5}}, False, id="idle_eq_busy"),
    pytest.param({"time": {"idle": 3, "busy": 5}}, False, id="stale_idle"),
    pytest.param({"time": {"idle": 5}}, False, id="busy_missing"),
    pytest.param({"time": {"busy": 5}}, False, id="idle_missing"),
    pytest.param(None, False, id="nondict_none"),
    pytest.param({"time": {"idle": "300", "busy": "200"}}, False,
                 id="non_numeric_no_coercion"),
    pytest.param({"time": {"idle": 5, "busy": 3}, "outcome": "succeeded"},
                 True, id="terminal_outcome"),
    pytest.param({"time": {"idle": 5, "busy": 3}, "outcome": "working"},
                 True, id="nont_terminal_outcome_no_gate"),
    pytest.param({"time": {"idle": 7, "busy": 2}}, True, id="outcome_absent"),
]


@pytest.mark.parametrize("session,expected", _MATRIX_CASES)
def test_w13_terminal_matrix(session, expected):
    """W13-1 matrix (T2): the strict idle > busy rule, both classifiers'
    shared verdict source. Covers equal timestamps, stale idle,
    missing-one-timestamp, non-numeric, and the three outcome cases."""
    import session_state

    assert session_state.TERMINAL_OUTCOMES == ("succeeded", "failed",
                                                "interrupted")
    assert session_state.is_terminal(session) is expected


# The four bool-timestamp payloads shared by the WR-01 rejection tests.
# In Python ``bool`` is a subclass of ``int``, so ``isinstance(True,
# (int, float))`` is True — without an explicit bool rejection an
# upstream serializer emitting ``true``/``false`` instead of epoch-ms
# could fabricate a false "done" (WR-01, phase 13 code review).
_BOOL_TIMESTAMP_CASES = (
    {"time": {"idle": True, "busy": False}},
    {"time": {"idle": 2, "busy": True}},
    {"time": {"idle": 1, "busy": True}},
    {"time": {"idle": False, "busy": False}},
)


def test_w13_predicate_rejects_bool_timestamps():
    """WR-01: a bool in ``time.idle``/``time.busy`` is never terminal.

    ``bool`` ⊂ ``int`` in Python, so the numeric guards alone would
    accept ``True``/``False`` as timestamps; the predicate must reject
    them explicitly (T-261212-01)."""
    import session_state

    for payload in _BOOL_TIMESTAMP_CASES:
        assert session_state.is_terminal(payload) is False, \
            f"is_terminal must reject bool timestamps: {payload!r}"


def test_w13_classifiers_agree_on_bool_timestamps():
    """WR-01 on both classifier surfaces: watcher._session_done and
    tools._api_session_status must return the shared non-terminal
    verdict for every bool payload — no divergence (T-13-01)."""
    import tools
    import watcher

    for payload in _BOOL_TIMESTAMP_CASES:
        assert watcher._session_done(payload) is False, \
            f"watcher diverges on bool timestamps: {payload!r}"
        assert tools._api_session_status(payload) == "working", \
            f"tools diverges on bool timestamps: {payload!r}"


def test_w13_match_outcome_consumes_shared_terminal_outcomes(monkeypatch):
    """IN-01: ``watcher._match_outcome`` must consume the shared
    ``session_state.TERMINAL_OUTCOMES`` — a single vocabulary source.

    Proven by narrowing the constant under monkeypatch and observing
    ``_match_outcome`` follow: an inline re-listed tuple would silently
    change the done-match outcome on any drift (T-261212-02)."""
    import session_state
    import watcher

    monkeypatch.setattr(session_state, "TERMINAL_OUTCOMES", ("succeeded",))
    assert watcher._match_outcome({"outcome": "succeeded"}, "done") == "succeeded"
    assert watcher._match_outcome({"outcome": "failed"}, "done") is None
    assert watcher._match_outcome({"outcome": "failed"}, "working") is None


def test_w13_both_classifiers_agree():
    """T-13-01 divergence is impossible: watcher._session_done and
    tools._api_session_status return the shared verdict for every matrix
    case; non-dict input maps to 'unknown' at the tool surface."""
    import session_state
    import tools
    import watcher

    for case in _MATRIX_CASES:
        session, expected = case.values
        assert watcher._session_done(session) is expected, \
            f"watcher diverges on {session!r}"
        if session is None:
            assert tools._api_session_status(session) == "unknown", \
                f"tool surface must map non-dict to unknown, got {session!r}"
        else:
            assert tools._api_session_status(session) == \
                ("done" if expected else "working"), \
                f"tools diverges on {session!r}"
