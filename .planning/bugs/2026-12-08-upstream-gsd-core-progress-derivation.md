# Upstream bug — progress derivation hors scope milestone (gsd-core)

**Date:** 2026-12-08 · **Composant:** @opengsd/gsd-core (`bin/lib/state.cjs`) · **Sévérité:** moyenne (corruption d'état à chaque écriture de metadata ; bannière TUI trompeuse)
**Statut:** signalé en amont — NE PAS patcher localement (directive utilisateur 2026-12-08)

## Symptôme

`gsd_run query state.record-session ...` réécrit le bloc `progress:` de STATE.md en pleine
milestone v1.1 (4 phases, 1 complétée) :

- `completed_phases: 1 → 8`
- `percent: 25 → 100`

La bannière TUI affiche alors « milestone complete » pendant l'exécution de v1.1. Observé sur
le commit `b2dfb0a` puis reproduit sur une réexécution immédiate (2026-12-08).

## Cause racine (vérifiée 2026-12-08)

ROADMAP.md porte **deux** tables de progression :

- `## Progress` (v1.0) — 8 lignes `Complete` (lignes 110–121)
- `## Progress (v1.1)` — phase 9 `Complete` 5/5 (ligne 207)

Le chemin de dérivation utilisé par l'écriture de metadata compte **hors du scope v1.1** :

- site d'écriture : `state.cjs:3449` — `progress['completed_phases'] = completedPhases`
- `completedPhases` provient du cache de scan disque **whole-document**
  (`state.cjs:3312`, `_diskScanCache` / walk des répertoires de phases ; le commentaire #3354
  parle de « whole-document total ») — pas de la dérivation bornée par milestone
  `deriveProgressFromRoadmap(roadmapScope, assertedMilestoneVersion ?? storedMilestone)`
  (`state.cjs:3258`, chemin `completePhaseCore`, correctement scopé)
- `total_phases` (4) vient toujours des headings ROADMAP scopés v1.1 → compteurs **mixtes**
  (8/4), `percent` recalculé à 100.

## Le ratchet ne protège pas

`state-document.cjs:1190-1200` ne préserve les compteurs stockés que si
`existing > derived`. Ici `derived` (8) > `existing` (1) → la régression passe le ratchet.

## Le parsing milestone n'est PAS en cause

`isMilestoneBoundedInRoadmap(ROADMAP, "v1.1")` = `true` ; heading reconnu ;
`hasAnyMilestoneSection` = `true` (forensics utilisateur 2026-12-08).

## Repro

Branche `dev`, ROADMAP avec table `## Progress` v1.0 + section `## Progress (v1.1)`,
STATE.md `progress: 4/1/25` → exécuter `gsd_run query state.record-session --stopped-at "X"`
→ `completed_phases: 8`, `percent: 100`.

## Action prise

- Pas de patch local de gsd-core (directive utilisateur).
- Workaround : normaliser STATE.md à `4/1/25` **après chaque écriture d'état**
  (record-session, planned-phase, …) — vérification systématique après chaque `gsd_run query state.*`.
- À signaler en amont : issue @opengsd/gsd-core.

## Pistes de fix (amont)

Le chemin d'écriture metadata (record-session et pairs) devrait utiliser la même dérivation
bornée par milestone que `completePhaseCore` (`state.cjs:3258`), ou scoper le scan disque aux
phases de la milestone assertée.
