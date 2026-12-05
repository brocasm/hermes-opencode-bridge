---
id: src-03
title: hermes-opencode-plugin (zaycruz)
type: source-web
retrieved: 2026-12-02
url: https://github.com/zaycruz/hermes-opencode-plugin
used_by: ["[[note-plugin-shape]]"]
---

# Source — hermes-opencode-plugin

## Extraits clés

- « ~/.hermes/plugins/opencode/ ← this repo; plugin.yaml ← Hermes plugin manifest; __init__.py ← registers tool via PluginContext; opencode_tool.py ← tool logic (self-contained) »
- « Hermes calls opencode(action="run", prompt="...", directory="/project") »
- « The tool spawns opencode run --format json as a subprocess »

## Ce que ça appuie / nuance

Confirme la forme de plugin Hermes (manifeste + `__init__.py` + logique auto-contenue) et le pattern de spawn `opencode run --format json`. Ne pilote PAS GSD ni les sessions v2 : brownfield léger seulement.
