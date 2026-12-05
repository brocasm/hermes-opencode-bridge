---
id: note-features-scope
title: Périmètre fonctionnel (sessions, ask-user, workflows GSD)
created: 2026-12-02
status: brut
tags: [périmètre, sessions, ask-user, gsd]
sources: ["[[src-02]]", "[[src-05]]"]
---

# Périmètre fonctionnel

Lister les sessions OpenCode ; retrouver les questions actives ; répondre aux « ask user » d'OpenCode ; démarrer de nouvelles sessions pour lancer des workflows ; piloter des workflows GSD.

## Précisions

- En v2, les « ask user » passent par les events `form.*` (et `session.form.*` pour répondre) — voir [[src-02]].
- Limite connue : l'SDK ne permet pas nativement de répondre aux question tool calls en mode serve (issue #19702) — voir [[src-05]].

## Vérification/source

- [[src-02]] — events `form.*`, inbox natif pour steer/queue.
- [[src-05]] — issue GitHub anomalyco/opencode #19702 sur l'incapacité de répondre aux question tool calls en mode serve.
