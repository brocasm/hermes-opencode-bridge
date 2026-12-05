---
id: note-plugin-shape
title: Forme du plugin
created: 2026-12-02
status: brut
tags: [forme, plugin-python, hermes]
sources: ["[[src-03]]", "[[src-04]]"]
---

# Forme du plugin

Un plugin Python pour Hermes — un orchestrateur externe, pas un remplacement de GSD : Hermes pilote le lancement/l'événement/l'abort/le pilotage ; l'exécution reste côté OpenCode/GSD.

## Précisions

- 2026-12-02 (réponse Mathieu) : Hermes pilote seulement le LANCEMENT du workflow et vérifie ensuite qu'il a bien été fait (ex. plan lancé ? review-plan lancé ? sinon délégation à une nouvelle session OpenCode). Pas de pilotage granulaire des phases.
- Brownfield léger : manifeste plugin + parseur JSON event stream et tests à reprendre de hermes-opencode-plugin ([[src-03]]).
- GSD : hiérarchie `.planning/`, agents gsd-executor/planner, MCP gsd-mcp-server ([[src-04]]).

## Vérification/source

- [[src-03]] — plugin Hermes `opencode` : `opencode run --format json`, parsing du JSON event stream.
- [[src-04]] — GSD : workflow discuss→plan→execute→verify, `.planning/`, MCP gsd-mcp-server.
