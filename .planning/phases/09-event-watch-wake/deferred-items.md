# Phase 9 — Deferred / Out-of-Scope Discoveries (09-01 executor)

Recorded per deviation rules: out-of-scope discoveries, NOT fixed in this plan.

## 1. `tests/test_smoke_e2e.py` import-time sys.path side effect (landmine)

- **Found during:** Task 1 (tracer test passed alone but failed in-suite).
- **Detail:** `tests/test_smoke_e2e.py` unconditionally does
  `PLUGIN_DIR = Path.home()/".hermes/plugins/hermes-opencode-bridge"; sys.path.insert(0, ...); import tools`
  at COLLECTION time, even when the module's tests are skipped
  (`HERMES_REAL_SMOKE=1` not set). This can leave the INSTALLED (stale) plugin
  directory first on `sys.path`, so a later `import watcher` in another test
  module resolves to the installed copy instead of the repo rewrite.
- **Mitigation applied in-scope:** `tests/test_watcher.py` carries the standard
  repo-first header (same pattern as conftest.py / test_launch_session.py), so
  repo modules win regardless of collection order.
- **Why not fixed:** live-smoke test file, out of 09-01's file ownership;
  parallel sessions are active on `dev`. The proper fix (repo-first header, or
  deferring the sys.path insert until the smoke tests actually run) belongs to
  whichever plan next touches `tests/` — suggested owner: 09-05 (sync/deploy
  plan, which also refreshes the installed copy and would shrink the hazard
  window) or a dedicated test-hygiene quick task.
- **Status:** open (tracked here so it is not silently dropped).

## 2. Installed plugin copy is stale until 09-05

- `~/.hermes/plugins/hermes-opencode-bridge/` still contains the pre-phase-9
  `watcher.py` (phantom event table, comma-joined types param). Runtime
  behaviour of the INSTALLED plugin therefore differs from the repo until the
  09-05 sync/deploy gate runs. Expected per plan ownership; recorded so the
  discrepancy is not mistaken for a regression.
