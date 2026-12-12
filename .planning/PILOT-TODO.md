-- Pilot todo — hermes-opencode-bridge / milestone v1.1
-- Source of truth when the Hermes todo panel is stale (deferred-tool bridge does not update the panel).
-- Updated: 2026-12-08 14:31 CET. Revision 3 of the session todo.

## Done
- [x] Phase 9 — Event Watch & Wake : 5/5 plans, verification 6/6 (issue #5 arm-time wake, untracked waiter fixed)
- [x] Python 3.14 — project .venv, suite 128 passed / 14 skipped
- [x] form_sweep promoted to an official tested script (scripts/session_tree.jq + form_sweep.sh + 7 tests)
- [x] Phase 10 discuss — 10-CONTEXT.md, decisions D-01..D-07
- [x] Phase 10 plan — 8 plans + research 79.6K + patterns; checker verify->revise->re-check it.2 (0 blocker, 3 advisories); gates §13 (coverage 6/6, decision 12/12)
- [x] Server reboot 13:56 — gateway/herdr/opencode back, sessions intact, 4 watches re-armed
- [x] 10-01 (wave 1) — watch registry + event cursor (WAKE-07) ; `4259695` + `10-01-SUMMARY.md`
- [x] 10-02 (wave 2) — registry takeover + cancel_watch/list_watches, 12-tool contract (WAKE-08) ; `f4c88b6` + `10-02-SUMMARY.md`
- [x] 10-03 (wave 3) — tree watch coverage (`tree: true`, closure from one session scan, full/degraded coverage, 12 levels) (WAKE-10) ; `26abebd` + `10-03-SUMMARY.md`, suite 170/14
- [x] 10-04 (wave 4) — arm-time tree sweep (descendant forms/permissions wake the root) + stopgap retired (`scripts/form_sweep.sh`, `session_tree.jq` deleted) ; `9032f92`, `10-04-SUMMARY.md`
- [x] 10-05 (wave 5) — WAKE-11 stale poller (`--until stale`, `--stale-after-ms`), frozen session wakes as additive `stale` on exit 2 ; `83f09f0`..`0752953`, `10-05-SUMMARY.md`
- [x] 10-06 (wave 6) — GATE-01 permission gate: pinned-safe permission auto-answered `once` after a check, arm-time tree permission handoff, `answer_permission`/`list_permissions` CLI ; `6ef7bcd`..`70a133f`

## In progress
- [x] 10-07 (wave 7) — WAKE-09 replay catch-up: log-route live probe (A2), replay hardening regression pins, SUMMARY `8843452` (289 l.)
- [x] 10-08 (wave 8) — docs/deploy gate : `plugin/COVERAGE.md` (route ledger + lignes D-12), contrat 12 outils dans les 2 README, rechargement manuel documenté ; `9149c05`..`a7e0117`

## Phase 10 — exécution terminée (8/8), vérification : **gaps_found (5/7)**
- [x] Vérification de phase — `10-VERIFICATION.md` : `status: gaps_found`, score **5/7 must-haves**
- [ ] **Gap 1 (SC1/WAKE-07)** — rejeu d'événement non empêché structurellement (E-27 cité verbatim) + corroboration au wake (E-29) : relire la liste pending avant d'émettre un wake d'escalade ; test d'acceptation « tree watch sur racine avec enfant à permission récente ⇒ aucun wake »
- [ ] **Gap 2 (SC5/GATE-01)** — CLI cassés reproduits à HEAD (CR-01) : `sys.argv[2:]` dans le dispatch + tests **en sous-processus** (exit 0 + une ligne JSON)
- [x] **Plans de fermeture créés** — `10-09`, `10-10` (curseur `tree_arm_high_water` + corroboration au wake, E-27/E-29), `10-11` (réparation de l'entrée CLI, E-28) ; révisés 2 fois ; **checker itération 3 en cours** (`ses_da40f31e`)
- [ ] **Exécution 10-09 → 10-11**, puis re-vérification de phase (itérer jusqu'au vert)
  - [x] 10-09 (corroboration des 2 routes pending au wake) — `2a08238`..`932b7d9`, SUMMARY ; `succeeded` 19:56
  - [x] 10-10 (suppression rejeu arbre, curseur `tree_arm_high_water`) — `6cb9713`..`168d92a`, SUMMARY ; `succeeded` 20:18
  - [ ] 10-11 (réparation entrée CLI, `sys.argv[2:]`, tests sous-processus) — exécuteur `ses_da3913f1`, parti 21:11
- [ ] **Étape humaine** — `hermes gateway restart` dans `w17:p1` (garde-fou bloque tout déclenchement depuis le gateway, E-30) puis `hermes gateway status` : le registre 12 outils ne devient live qu'après ce rechargement
- [ ] Clôture + phase 11 (Session Resume)

## Pending — phase 10 gates
- [ ] Verify the 7 criteria: cursor WAKE-07, registry-replaces, cancel/list_watches 12 tools WAKE-08, verified replay WAKE-09, answerable permissions GATE-01, tree WAKE-10, liveness WAKE-11
- [ ] Close artefacts — ROADMAP § Progress (v1.1) still reads "10. | 0/1 | Not started", 10-VERIFICATION.md, SUMMARY
- [ ] Metrics — STATE oscillates 1/25 <-> 8/38 on every write; gsd-core derivation bug to report upstream + normalise

## Pending — phases 11 and 12
- [ ] Phase 11 discuss + plan — resume_sessions by ID, prompt-live-first guard, actionable refusals (RESUME-01/02)
- [ ] Phase 11 execute — resume_sessions + real tests in a throwaway workspace
- [ ] Phase 11 close — verify RESUME-01/02
- [ ] Phase 12 — Real Tests & Smoke v1.1 : watcher regression, resume smoke, repo->install sync + 12-tool count

## Pending — backlog and wrap-up
- [ ] Backlog outside any phase — generic dispatcher `tools.py call <tool> --json`
- [x] ~~Desktop watch-status view~~ — OUT OF SCOPE (Q2), reactivatable without a schema change
- [ ] Learning — gsd-extract-learnings, OpenViking/MemPalace, skill patch
- [ ] Final report — piloting strategy vs bridge improvements, column by column
- [ ] Gateway reload (hermes pm install + gateway restart) to load the 12 tools
