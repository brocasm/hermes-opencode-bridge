# q03 — Transport : HTTP d'abord, fallback CLI / herdr

- Date: 2026-12-02
- Question: HTTP direct vers `opencode serve` (service v2 partagé), CLI subprocess, ou les deux ?
- Réponse (Mathieu): HTTP d'abord, avec fallback sur la CLI (ou un autre mécanisme pour le besoin — herdr/Linux). Hermès vérifiera si l'API OpenCode couvre déjà l'ensemble des besoins ; certainement oui.
- Voie retenue: transport HTTP sur le service v2 partagé comme unique chemin principal ; CLI subprocess `opencode run` comme fallback de lancement ; herdr/Linux éventuellement en dernier recours selon le besoin.
- Validation (2026-12-04): HTTP direct comme transport principal (REST + event stream SSE), CLI `opencode api` comme fallback pour les appels one-shot. Raison: CLI est one-shot sans stream d'événements ; le streaming d'événements est la primitive nécessaire pour surveiller un workflow GSD en direct. HTTP lui-même couvre session.command, session.form.*, session.create, etc.
- Statut: tranché.
