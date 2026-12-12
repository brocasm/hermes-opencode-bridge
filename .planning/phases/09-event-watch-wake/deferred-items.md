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
- **Status:** resolved (09-05, by sync ordering). The 09-05 deployment gate synced the tracked tree into the install root BEFORE any smoke run, and the post-sync `diff -rq plugin/ <install> -x __pycache__` gate is empty — the installed copy is now byte-identical to the repo, so the collection-time `sys.path.insert` shadowing resolves to identical code and is inert. The structural fix (repo-first header, or deferring the insert until the smoke tests run) remains a future test-hygiene option for any phase that diverges the trees again; it is no longer a live hazard.

## 2. Installed plugin copy is stale until 09-05 — RESOLVED (09-05 Task 2)

- **Status:** resolved. The one-way sync `rsync -a --exclude '__pycache__' plugin/ "$HOME/.hermes/plugins/hermes-opencode-bridge/"` ran in 09-05 Task 2; the post-sync `diff -rq` gate is empty (exit 0), both `__init__.py` trees read 10 registrations, and a fresh interpreter loading the installed copy printed `installed-ok` with the exact ten-key payload order. The installed tree now carries the phase-9 code; the gateway reload (`hermes gateway restart` + `hermes gateway status`) remains the outstanding human step before manual live orchestration through the agent's tool list.
- (Original record:) `~/.hermes/plugins/hermes-opencode-bridge/` still contains the pre-phase-9
  `watcher.py` (phantom event table, comma-joined types param). Runtime
  behaviour of the INSTALLED plugin therefore differs from the repo until the
  09-05 sync/deploy gate runs. Expected per plan ownership; recorded so the
  discrepancy is not mistaken for a regression.
