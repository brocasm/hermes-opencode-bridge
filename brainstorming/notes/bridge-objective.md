---
id: note-bridge-objective
title: Objectif du bridge Hermes ↔ OpenCode
created: 2026-12-02
status: brut
tags: [objet, bridge]
sources: ["[[src-02]]"]
---

# Objectif du bridge

Le but du projet est de créer un plugin Python pour Hermes. Le but de ce bridge, c'est de pouvoir permettre à Hermes d'orchestrer finement un agent OpenCode — en pouvant lister les sessions, trouver des questions actives, répondre à des « ask user » d'OpenCode s'il y a des questions ouvertes, piloter ce genre de choses, démarrer de nouvelles sessions pour lancer des workflows et piloter des workflows GSD.

## Précisions

- 2026-12-02 (réponse Mathieu) : Hermès + bridge OpenCode = rendre les workflows GSD un peu plus autonomes. Hermès pilote la chose et réfléchit à certaines étapes — c'est un mode de pilotage automatique GSD avancé.


## Vérification/source

- [[src-02]] (guide de migration V2) confirme que v2 renomme `question.*` en `form.*` et que `session.form.*` couvre la réponse — c'est un point critique pour « répondre à des ask user ».
