---
id: src-05
title: OpenCode issue #19702 — SDK ne peut pas répondre aux question tool calls
type: source-web
retrieved: 2026-12-02
url: https://github.com/anomalyco/opencode/issues/19702
used_by: ["[[note-features-scope]]"]
---

# Source — anomalyco/opencode #19702

## Extraits clés

- « SDK cannot handle `question` tool interaction (no way to respond to tool calls in serve mode) »

## Ce que ça appuie / nuance

Limite connue : via SDK/serve, la réponse aux « ask user » n'est pas native en mode V1 — en v2 (`session.form.*`), la voie peut être différente. À vérifier contre l'API v2 locale avant de promettre cette fonctionnalité.
