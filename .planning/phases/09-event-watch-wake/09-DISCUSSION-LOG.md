# Phase 9: Event Watch & Wake - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-07
**Phase:** 9-Event Watch & Wake
**Areas discussed:** Surface du watch & opt-in loop, Contrat du payload de wake, Politique timeout & boucle, Blocked non confirmé & détection

---

## Surface du watch & opt-in loop

| Option | Description | Selected |
|--------|-------------|----------|
| Étendre watch_session | Nouveaux params optionnels (loop_through_blocked, payload enrichi) ; préserve le compteur 11→12 pour cancel_watch (phase 10) ; cohérent avec la note v2 « split only if semantics diverge » | ✓ |
| Nouvel outil watch_events | Surface générique dédiée dès maintenant ; casse le contrat de comptage WAKE-08 et duplique la sémantique | |
| You decide | L'agent choisit | |

**User's choice:** Étendre watch_session (Recommandé)

| Option | Description | Selected |
|--------|-------------|----------|
| Paramètre par appel | `loop_through_blocked: true` sur watch_session ; pas d'état caché, défaut OFF naturel, décision par watch ; cohérent avec le CLI existant | ✓ |
| Config persistante | Réglage global plugin appliqué à tous les watches ; risque de comportement global caché | |
| Les deux (param > config) | Config globale + surclassement par appel ; deux sources de vérité | |
| You decide | L'agent choisit | |

**User's choice:** Paramètre par appel (Recommandé)

**Notes:** Aucun.

---

## Contrat du payload de wake

| Option | Description | Selected |
|--------|-------------|----------|
| Enum 2 valeurs + texte | `rearm: "re-arm-fresh" \| "drop"` + `next_action` texte libre ; minimal, stable, décodable par le LLM au réveil | ✓ |
| Objet structuré | `rearm: {action, reason, session_state}` ; plus riche mais surface à maintenir et risque de divergence | |
| You decide | L'agent choisit | |

**User's choice:** Enum 2 valeurs + texte (Recommandé)

| Option | Description | Selected |
|--------|-------------|----------|
| Set minimal utile | `fired_event` + statut matched + `session_id` + outcome + indicateur formulaire (confirmé/non confirmé) ; reste single-line JSON | ✓ |
| Ultra-minimal strict | `fired_event` + statut + `session_id` uniquement ; Hermes re-query à chaque réveil | |
| Snapshot riche | Extrait payload session (time.busy/idle, outcome, nb formulaires, dernière erreur) ; risque de dépasser le mode concise gateway (WAKE-06) | |

**User's choice:** Set minimal utile (Recommandé)

**Notes:** Aucun.

---

## Politique timeout & boucle

| Option | Description | Selected |
|--------|-------------|----------|
| Réutiliser --timeout-ms | Budget global de tout l'arc (défaut 30 min) ; un seul knob, sémantique « durée de vie du process watcher » | ✓ |
| Paramètre global séparé | `--loop-timeout-ms` dédié avec défaut plus long ; second knob à maintenir | |
| You decide | L'agent choisit | |

**User's choice:** Réutiliser --timeout-ms (Recommandé)

| Option | Description | Selected |
|--------|-------------|----------|
| Wake exit 2 + rearm drop | Exit 2 + un wake (WAKE-02) avec état d'arc connu et `rearm: "drop"` ; pas de boucle automatique ; réarm explicite par Hermes | ✓ |
| Wake exit 2 + rearm fresh | Supervision continue automatique ; risque de boucle de re-arm si timeout structurel | |
| You decide | L'agent choisit | |

**User's choice:** Wake exit 2 + rearm drop (Recommandé)

**Notes:** Aucun.

---

## Blocked non confirmé & détection

| Option | Description | Selected |
|--------|-------------|----------|
| Champ form_confirmed | `form_confirmed: true\|false` additif ; enum de statuts stable (done\|blocked\|timeout\|error) ; aligné WAKE-06 « enrichissement additif » ; Hermes vérifie via list_pending_forms si false | ✓ |
| Statut blocked-unconfirmed | Statut dédié ; plus visible mais change l'enum et duplique la sémantique blocked | |
| You decide | L'agent choisit | |

**User's choice:** Champ form_confirmed (Recommandé)

| Option | Description | Selected |
|--------|-------------|----------|
| Dual-path : in-stream + fallback API | In-stream `form.created`/`permission.asked` en principal (WAKE-01) + check API en fallback (chutes SSE, arm-time) ; WAKE-01 vise les types fantômes, pas la suppression du fallback | ✓ |
| In-stream only | Détection blocked strictement in-stream ; régression de résilience si le stream SSE tombe | |

**User's choice:** Dual-path : in-stream + fallback API (Recommandé)

**Notes:** Aucun.

---

## Todos repliés / revus

- **Repliés dans la phase 9 :** « Subscribe to OpenCode events with session watcher and wake-up on fire » (cœur WAKE-01/02/06) et « watch_session: wake immediately when armed after session is already done/blocked » (Gitea issue #5 = WAKE-03).
- **Revus, non repliés :** « Resume HERDR OpenCode session by session ID » (phase 11, RESUME-01/02) et « Prevent throwaway wrapper scripts; add generic tool dispatcher » (exigence Active distincte, hors périmètre WAKE).

## the agent's Discretion

- Source de vérité du test de régression live-enum (WAKE-01) : fixture figée vs sonde live — au choix du planner/researcher dans la contrainte « real tests ».
- Nommage exact des champs JSON au-delà du vocabulaire contractuel (`rearm`, `next_action`, `form_confirmed`, `fired_event`).

## Deferred Ideas

Aucune idée neuve — la discussion est restée dans le périmètre de la phase. Les items v2 (daemon, multi-session watch, wake coalescing, flip du défaut loop) sont déjà tracés dans REQUIREMENTS.md § v2.
