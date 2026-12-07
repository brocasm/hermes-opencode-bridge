# ORCHESTRATION_LOG — hermes-opencode-bridge

Main courante Hermes (pilote). Stratégie: OpenViking “stratégie d'orchestration gsd via hermes et opencode” (event-driven, autonomie sauf décision PO/blocage non résoluble, watcher + re-arm, pas de `hermes chat` CLI, pas de wrappers jetables).

## 2026-12-07 08:40 CET (session Hermes, pilote)

- **Contexte**: v1.1 « Session Wake & Resume » en planning. Session GSD active `ses_db2fca10bffeN4mJ79l89fXgZS` (orchestrator-gsd, herdr pane `w1B:p4`, workspace bridge).
- **Blocage 1 (form HTTP)**: `frm_24f61b8de001VsJe7o0UsmozMC` (Requirements, q0 yes/adjust, recommandation `yes`, confirmation 13 requirements WAKE-01..09/RESUME-01..02/TEST-03).  
  **Action (autonome, non cassant)**: `answer_form` => `yes` (recommandé).  
  **Watcher**: `watch_session` armé `wait-119267` (pid 119267, until blocked,done, 7200000ms) puis process sorti immédiatement (pattern issue #5 / état déjà terminal côté watcher). Aucun wake reçu.
- **Blocage 2 (question TUI, pas form HTTP API)**: prompt OpenCode “Comment proceed pour l’étape 10 ? roadmap v1.1 parallèle complet non commité”. Options incluaient `1. Adopter + renuméroter 9-12 (Recommended)`. `list_pending_forms` = 0, mais pane bloqué.  
  **Action (autonome, recommandée, cohérente règle numérotation continue)**: `herdr pane send-keys w1B:p4 enter` (sélection option 1 recommandée).
- **Résultat vérifié**: agent a renuméroté/adopté roadmap 9-12, restauré traceability REQUIREMENTS, commité `104f70f` + taggé todos `bfe3748`. `git status` propre hors `.planning/state.json`, `.planning/config.json.bak-*`, `.planning/research/.cache/`. Session API: `outcome=succeeded`, `forms=0`. Pane: “Next Up — Phase 9: Event Watch & Wake… /gsd-discuss-phase 9”.
- **Watcher**: ré-armé `wait-163878` puis sorti immédiatement (session déjà done/succeeded) — pas de wake attendu.
- **Décision/notes**:
  - Pas de `hermes chat` CLI. Pas de wrapper jetable. Outils plugin/directs.
  - Limite observée: question TUI != form HTTP (`/session/:id/form` vide) => `answer_form` non applicable; inspection pane nécessaire. Watcher peut sortir sans wake utile si armé sur état déjà terminal (issue #5).
  - `bridge-todos-gsd` nom herdr non résolu (`agent_not_found`) mais session_id/pane valides.
- **Prochaine action**: lancer `/gsd-discuss-phase 9` (ou plan direct) via flux GSD, avec watcher armé après lancement et re-arm après chaque blocked. Vérifier model_overrides avant exécution phase.


## 2026-12-07 09:03 CET — Phase 9 lancée (pilotage end-to-end)

- **Décision utilisateur**: lancer phase 9 et mener de bout en bout (autonomie sauf décision PO bloquante/cassante). Todo list utilisée pour suivi.
- **Stratégie OpenViking appliquée**: event-driven, `launch_session` + `watch_session` (pas polling/CLI hermes chat/pas wrappers jetables), ré-armement watcher après chaque blocked/answer, autonomie sur routing non cassant, escalade PO seulement si design/risque/ambiguïté produit.
- **Session**: `bridge-gsd-phase9` / `ses_db04294b6ffeglb5WOyAiZgQZe` (orchestrator-gsd, `w1B:pE`, cwd repo). Prompt: `/gsd-discuss-phase 9`.
- **Watcher**: `wait-276026` sorti (pid mort) alors que session encore `working` (re-armé). Watcher actif: `wait-283668` pid 283668 (blocked,done, 7200000ms).
- **État**: discuss-phase 9 en cours, aucun form pending. Prochaines étapes: discuter→(research)→plan→execute→verify/review/gates→clôture phase 9.
- **Form `frm_24fc16d90001Nb41xGDOoCw1m6` (discuss-phase 9, "Questions") répondu en autonomie** (routing/scope, non cassant) : q0=todos repliés `event-subscription watch+wakeup` + `watch_session wake immédiat (issue #5)` (périmètre WAKE-01/02/03/06) ; exclus `resume session by ID` (Phase 11) et `generic tool dispatcher` (Active distinct). q1=4 zones de discussion sélectionnées (surface watch/opt-in loop, contrat payload wake, politique timeout/boucle, blocked non confirmé & détection). Watcher ré-armé `wait-300498` (pid 300498) sur `ses_db04294b6ffeglb5WOyAiZgQZe`.


## 2026-12-07 14:56 CET — Reprise post-redémarrage : phase 9 débloquée (pilotage autonome)

- **Contexte** : serveur redémarré pendant le pilotage ; watcher `wait-300498` (pid 300498) **mort** → aucun wake. Session discuss GSD `ses_db04294b6ffeglb5WOyAiZgQZe` (orchestrator-gsd, `w1B:pE`) vivante mais bloquée sur un form sans réponse.
- **Découverte** : form `frm_250a819e6001` « Questions » (q0 Surface du watch, q1 opt-in loop) en attente — la discussion avait progressé après le form 09:03 puis re-bloqué ; q0/q1 jamais répondues (watcher mort).
- **Action 1 (autonome, non cassant)** : répondu q0=`Étendre watch_session (Recommandé)` (préserve contrat comptage outils WAKE-08 11→12 ; aligné note v2 « ne scinder en watch_events que si sémantique diverge ») et q1=`Paramètre par appel (Recommandé)` (aligné WAKE-05 opt-in défaut-OFF, pas d'état caché, cohérent CLI `--until`/`--timeout-ms`). HTTP 204, form vidé.
- **Action 2 (autonome, routing)** : re-blocage sur `frm_250b6e8a6001` « Suite ? » (`More questions` vs `Next area`) → répondu `Next area` (zone 1 Surface+opt-in couverte → zone 2 Contrat payload de wake). HTTP 204.
- **État** : discussion en cours (zone 2 : contrat payload wake), aucun form pending. `.planning/phases/` toujours vide (pas de CONTEXT.md). `state.json` périmé (ne liste que phases v1.0 1–8, next=« discuss the first phase ») — machine-managed, ne pas modifier à la main.
- **Stratégie de pilotage** : autonomie sur routing/scope non cassant avec recommandation ancrée dans exigences verrouillées (WAKE-05/08, note v2) ; escalade PO si décision design/risque/ambiguïté produit à confiance faible. Watcher mort → polling API direct (serve bridge `127.0.0.1:49374`, plugin `config.resolve_service` + `client.build_client`).
- **Prochaine action** : monitorer `ses_db04294b` ; répondre/escalader les forms des zones 2–4 (payload, timeout & boucle, blocked non confirmé) ; dès CONTEXT.md écrit → `/gsd-plan-phase 9`.

### Zone 2 (contrat payload wake) répondu — 14:58 CET

- Form `frm_250cb17e8001` « Questions » (q0 Payload/WAKE-04, q1 Snapshot/WAKE-06) → répondu en autonomie (recommandations explicites, ancrées dans exigences verrouillées, non cassant ; consensus « You decide » concordant) : q0=`Enum 2 valeurs + texte (Recommandé)` — enum machine `re-arm-fresh`/`drop` + `next_action` texte libre (minimal, stable, décodable par le LLM au réveil) ; q1=`Set minimal utile (Recommandé)` — fired_event + statut matched + session_id + outcome + indicateur form confirmé/non confirmé (décisionnable sans re-query, reste single-line JSON conforme WAKE-06). HTTP 204, form vidé. Discussion enchaîne zone 3 (politique timeout & boucle).
- **Form `frm_250e1f2ae001ZeF1MtTlSIkToB` (discuss-phase 9, "Done") répondu en autonomie** (routing, non cassant) : q0=`I'm ready for context` — les 4 zones grises ont produit des décisions (surface watch opt-in loop, contrat payload wake/rearm enum, timeout=budget global, blocked non confirmé form_confirmed dual-path) ; CONTEXT.md phase 9 à rédiger par l’agent. Watcher ré-armé `wait-298378` (pid 298378) sur `ses_db04294b6ffeglb5WOyAiZgQZe`.
- **Correction pilote (erreur signalée par le PO)** : la planification phase 9 n’est PAS terminée. 4 plans sur 5 écrits (`09-01`..`09-04-PLAN.md`) ; le 5e est en cours — `gsd-planner` session enfant `ses_dae947dfcffe3MWcZ5bKEv31YA` (« Plan 09-05 (chunked 5/5) », `busy`, sans `idle`). Le parent `ses_db04294b…` était `succeeded`/idle depuis ~4 min : son `done` signifie « turn terminé après spawn », pas « planning fini » — je l’avais lu à tort comme terminé. Watcher ré-armé sur **l’enfant qui travaille** (`wait-543450`, pid 543450). Exécution phase 9 **interdite** avant 5/5 + verdict `gsd-plan-checker`.
- **BUG confirmé — le watcher ne peut pas réveiller** : `watch_session` spawn lui-même le waiter avec `subprocess.Popen(..., start_new_session=True)` (`plugin/tools.py` ~L500). Détaché = invisible du gateway Hermes = `notify-on-complete` impossible à attacher = **aucun wake, jamais**. Les « wakes » précédents étaient mes re-vérifications manuelles. Preuve : 2 waiters sortis sur transitions réelles (fin du plan 09-05, fin du plan-checker) sans aucune notification.
  **Correctif immédiat appliqué** : le waiter tourne maintenant comme process **tracké gateway** via `terminal(background=True, notify=True)` → `proc_923755732057` (pid 574224, `notify_on_complete: true`) sur `ses_dae824933ffeT2V6SvtKpOAoWk` (« Revise Phase 9 plans (W-1..W-3) », `gsd-planner`, en cours).
  **Correctif durable à coder (via OpenCode)** : `watch_session(spawn=False)` qui ne retourne que la commande, + corriger la `note`/docstring mensongère ; todo `.planning/todos/pending/2026-12-07-watch-session-untracked-waiter-no-wake.md` (severity blocker).
- **État réel phase 9** : 5/5 plans écrits (`09-01`..`09-05`), `gsd-plan-checker` « Check Phase 9 plans » = succeeded, puis révision lancée par `gsd-planner` (« Revise Phase 9 plans (W-1..W-3) ») — **planification toujours en cours**, exécution interdite.

- **Planification phase 9 TERMINÉE (vérifié)** : 5/5 plans, `gsd-plan-checker` succeeded, révision `gsd-planner` close sur `6066842 docs(09): address plan-review warnings W-1..W-3` puis `c23bd51 docs(09): create phase plan`. Parent et enfant en état terminal.
- **Décision architecture wake (PO, option A)** : la base SQLite devient file d’attente de wakes (`wake_requests`) + un **unique relais tracké** (`plugin/relay.py`, `terminal(background=True, notify=True)`) qui poll, imprime le wake, marque `delivered` et sort → notify réveille le pilote → ré-armement. MQTT rejeté (pas de client Hermes, broker inutile, la file fait broker). Consommateur natif `plugin_api` (option B) gardé en stretch (API JSON-RPC d’injection non vérifiée). Rangé en **phase 10** (dedupe/takeover déjà différé là par 09-02). Todo: `2026-12-07-gateway-wake-queue-relay.md` (`resolves_phase: 10`). Table créée au même commit que `watchers`/`watcher_events`.
- **Exécution phase 9 lancée** : `bridge-p9-execute` / `ses_dae52705affeFlQ4mY0Xk7Xugf` (pane `w1B:pH`, titre « Phase 9 plan execution », status working). Le 1er `launch_session` n’avait pas soumis le prompt (`session_pending`, titre « OpenCode ») → renvoi explicite via `herdr agent prompt`. Waiter armé en process **tracké gateway** : `proc_1a7b4b7f2c06` (pid 646301, notify_on_complete) — pendant l’exécution les événements sont fréquents, donc le read timeout SSE de 10 s ne devrait pas tuer le flux.
