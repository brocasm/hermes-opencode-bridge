---
id: note-audit-gaps
title: Audit de la map — zones grises à approfondir
created: 2026-12-04
status: précisé
tags: [audit, recherche, tests-empiriques]
sources: []
---

# Audit de la map — points à approfondir

Audit réalisé en réponse à « faire un audit de cette map et d'autres zones grises qu'on aurait oublié de discuter ou autre ».

## Zones grises identifiées

1. **Contract de réponse form.* exact** — la lecture fonctionne (`session.form.list` → `{"data": []}`, `form.list` → global, vide) ; mais le contrat d'écriture (répondre à une question ouverte) n'a pas été testé. À valider empiriquement sur un ask-user réel.
2. **Stream d'événements** — `event.subscribe` bloque (180 s, streaming confirmé) ; `event.list` n'existe pas. La forme exacte des types d'événements en v2 (facts/inbox/terminal) n'est pas vérifiée. À vérifier par inspection réelle.
3. **Consentement / permission flows** — la réponse aux ask-user est bien un canal d'interaction ; les permissions d'OpenCode ne sont pas contournées. À tester que le bridge ne perturbe pas le flow de consentement.
4. **« Review-plan lancé ? »** — comment détecter qu'une étape GSD attendue a été lancée ? Par l'agent `gsd-review`/`gsd-plan-checker` dans la liste de sessions ? Par des events ? À vérifier contre les sessions GSD existantes.
5. **Mémoires OpenViking côté bridge** — comment le bridge charge/trie la mémoire OpenViking pour la réflexion ask-user (quel scope ?) — ouvert, à trancher.
6. **Choix du mode de test** — local vs container Docker : à prendre (cf. q05).
7. **Fallback CLI** — dans quels cas on bascule sur le CLI subprocess (quand le service ne répond pas ?) et dans quel ordre (HTTP → CLI → herdr) — à trancher.
8. **Aborted/erreur/disconnect** — comment Hermes gère une session qui échoue, est interrompue ou dont le service disparaît (reconnexion) — ouvert.

## Partiellement tranché / validé

- q01 (ask-user) : voie `session.form.*` confirmée, contrat exact à tester.
