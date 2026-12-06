---
date: "2026-12-06 18:34"
promoted: false
---

Quand le mode HERDR est activé, il faut qu'on puisse faire un résumé session pour récupérer le session ID de OpenCode et le relancer dans HERDR.

## Précisions

### 2026-12-06 — clarification (Kirosbr)

- `resume_sessions` est un tool qui permet de relancer une ancienne session.
- **Mode HERDR activé** : il faut relancer, dans un tab herdr, une session OpenCode avec les paramètres permettant de reprendre la session ciblée (donc récupérer le session ID OpenCode d'abord — lien avec « résumé session »).
- **Mode API native** : pas besoin de passer par herdr ; on relance simplement un prompt dans la session existante.
- Déclencheur implicite : besoin de reprendre une session OpenCode existante (ex. après interruption / reprise de travail) quand le backend de lancement est HERDR.
