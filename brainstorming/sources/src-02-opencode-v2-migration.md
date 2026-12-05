---
id: src-02
title: Guide de migration OpenCode V2 — Kimaki
type: source-web
retrieved: 2026-12-02
url: https://kimaki.dev/blog/opencode-v2-migration
used_by: ["[[note-opencode-v2-api]]", "[[note-features-scope]]", "[[note-bridge-objective]]"]
---

# Source — Kimaki : guide de migration OpenCode V2

## Extraits clés

- « OpenCode V2 is a rewrite of the server, the plugin API and the SDK. »
- « Questions | `question.*` | `form.*` events, `session.form.*` calls »
- « abort + replay prompt → native inbox (steer, queue) »
- « one server per client → one shared background service »

## Ce que ça appuie / nuance

C'est le socle technique de la cible : tout nouveau bridge doit viser l'API v2 (client `@opencode/client`, events `form.*`, inbox steer/queue, service partagé). Prudence : source de blog tierce, mais cohérente avec la doc officielle ; les formes exactes des calls `session.form.*` doivent être confirmées par inspection réelle de l'API v2 locale.
