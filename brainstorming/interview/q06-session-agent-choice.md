# q06 — Création de session : agent / modèle / effort de raisonnement

- Date: 2026-12-04
- Origine (Mathieu): quand on ouvre une nouvelle session / nouvel agent, on veut choisir quel agent OpenCode on lance, avec quel modèle et quel effort de raisonnement dans cette session-là. À vérifier : est-ce qu'on peut le faire via l'API REST, ou on passe par la CLI ?
- Contexte technique (docs): les agents OpenCode sont configurés avec `model: {providerID, model, variant}` ; `variant` sélectionne le variant (reasoningEffort). Une session garde son propre modèle séparé. Docs : opencode.ai/docs/agents et /docs/models.
- Résultats empiriques (2026-12-04, service local v2.4.3):
  - `session.create --data '{}'` → OK, crée une session vide (id, location).
  - `session.create --data '{"agent":"build","model":{"providerID":"cachyos","modelID":"inkling-2-mini","variant":"default"}}'` → 400: `Missing key at [\"model\"][\"id\"]`.
  - `session.create --data '{"agent":"build","model":{"providerID":"cachyos","id":"inkling-2-mini","variant":"default"}}'` → OK. Le modèle est créé avec `id` (et non `modelID`).
  - Deux sessions vides ont été créées (ses_dbe49e923ffeSvuwD41OCCOvFV, ses_dbe49d470ffe59vL36v9DwKTh1) sans aucun prompt — aucune session réelle ne tournait.
- Statut: tranché partiel — `session.create` accepte `{agent, model: {providerID, id, variant}}`. Pas d'API de suppression (`session.delete`/`session.close` → operation not found).
