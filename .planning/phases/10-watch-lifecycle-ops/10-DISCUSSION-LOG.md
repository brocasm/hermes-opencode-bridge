# Phase 10: Watch Lifecycle Ops - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-08
**Phase:** 10-Watch Lifecycle Ops
**Areas discussed:** ID requirement pour 10-D, Profondeur de l'arbre, Compte d'outils 10→12, Sémantique WAKE-11

---

## ID requirement pour 10-D

| Option | Description | Selected |
|--------|-------------|----------|
| WAKE-10 | Créer un ID de requirement dédié pour la veille d'arbre (recommandé — traçabilité propre, chaque ID de PLAN devant exister dans REQUIREMENTS.md) | ✓ |
| Étendre GATE-01 | Incorporer l'arbre dans le texte existant de GATE-01 | |
| Pas d'ID | Mapper 10-D sur GATE-01 + WAKE-07 sans ID dédié | |

**User's choice:** WAKE-10 (créé pour la veille d'arbre)
**Notes:** WAKE-11 était déjà réservé au liveness par le pilote ; l'arbre prend le prochain ID libre.

---

## Profondeur de l'arbre

| Option | Description | Selected |
|--------|-------------|----------|
| Arbre complet récursif | Chaîne parentID récursive — couvre les sous-agents imbriqués ; route children vérifiée live avant planification (recommandé) | ✓ |
| Enfants directs seulement | 1 niveau — la preuve observée (frm_2548… sur ses_dab7…) ; MVP minimal | |

**User's choice:** Arbre complet récursif parentID, route children vérifiée live avant planification
**Notes:** Contrainte PO « aucun critère de succès sur une route jamais appelée » appliquée à la route children comme à la route event-log.

---

## Compte d'outils 10 → 12

| Option | Description | Selected |
|--------|-------------|----------|
| 10 → 12 avec list_watches | Wording corrigé sur le registre mesuré (10 outils) ; cancel_watch + list_watches = 12 ; gate phase 12 aligné (recommandé) | ✓ |
| 10 → 11 | cancel_watch seulement ; list_watches repoussé — contredit Q2 | |
| Garder « 11 → 12 » | Faire confiance au compte périmé du ROADMAP/D-01 | |

**User's choice:** Corriger la wording en 10 → 12 outils avec list_watches inclus
**Notes:** Mesure du jour : 10 outils dans `plugin/__init__.py` (repo ET installé). Le « 11 → 12 » de 09-CONTEXT D-01 et du ROADMAP était off-by-one ; correction portée dans 10-CONTEXT D-02 (09-CONTEXT reste un artefact historique, non réécrit).

---

## Sémantique WAKE-11

| Option | Description | Selected |
|--------|-------------|----------|
| Défaut 30 min | Aligné sur le défaut `--timeout-ms` de Phase 9 (D-05) (recommandé) | ✓ |
| Défaut 25 min | Colle à la détection observée du run figé | |
| Défaut 15 min | Détection plus agressive | |
| Mapping : status additif `stale` + exit 2 | Pas de nouveau code de sortie ; vocabulaire évolutif par addition (précédent `matched` en Phase 9) (recommandé) | ✓ |
| Mapping : fired_event/detail seulement | Vocabulaire de statut inchangé | |

**User's choice:** Défaut `--stale-after-ms` 30 min ; mapping status additif « stale » + exit 2
**Notes:** L'âge est calculé sur `time.updated` (pas l'arrivée d'événements) — un run figé ne produit aucun événement.

---

## Décisions PO antérieures (confirmées, non rediscutées)

- **Q1** : le pilote auto-répond `once` pour la classe sûre seulement (inspection read-only, tests, `git status/diff/log`) ; `always` et tout ce qui est destructeur restent PO-only. AF-7 (jamais de réponse auto aux *formulaires*) inchangée.
- **Q2** : pas de pane desktop dans Phase 10 ; registre + `list_watches` livrés ; le pane pourra lire `list_watches` sans changement de schéma.
- **Hors périmètre (ne pas rouvrir)** : relay/gateway queue (retiré par le PO), MQTT, multi-session watch (D-5).
- **Contrainte verrouillée** : aucun critère de succès sur une route jamais appelée → routes event-log (WAKE-09) et children (WAKE-10) vérifiées live avant planification.

## the agent's Discretion

- Format de persistance du curseur (layout fichier, sequence vs timestamp) sous `~/.local/state/hermes-opencode-bridge/watches/`.
- Cadence de polling pour la détection stale et mécanique de lecture `time.updated`.
- Noms exacts des champs JSON au-delà du vocabulaire contractuel (`gate`, `stale`, `rearm`, `next_action`, `form_confirmed`, `fired_event`).
- Forme de sortie de `list_watches` (lit le registre ; chaîne JSON par convention outil).

## Deferred Ideas

- Pane desktop « Watchers » (Q2 — reporté ; `list_watches` sera sa source de données).
- Multi-session watch (D-5 — v2 ; le registre prérequis est livré par cette phase).
- Relay gateway / wake queue (retiré par le PO — ne pas rouvrir).
- MQTT (hors périmètre — pas de client dans Hermes).
- Generic tool dispatcher (requirement Active distinct, sans mapping WAKE).

## Notes de processus

- Checkpoint incrémental non écrit : les 4 zones ont été résolues en un seul passage (réponses du pilote dans la question de sélection), sans fenêtre d'interruption ; CONTEXT.md est l'encre canonique.
- Todos repliés : `2026-12-07-permission-prompts-not-answerable.md` → GATE-01/10-C ; `2026-12-07-watch-session-untracked-waiter-no-wake.md` → WAKE-07/08.
- Todos revus non repliés : event-subscription (Phase 9, livré), issue #5 (Phase 9, livré), resume (Phase 11), desktop-view (Q2 différé), generic-dispatcher (requirement distinct).
