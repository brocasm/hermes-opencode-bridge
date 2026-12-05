# q01 — Ask-user : voie d'exécution

- Date: 2026-12-02
- Question: Comment Hermes récupère et répond aux « ask user » d'OpenCode ?
- Réponse (Mathieu): Hermes doit récupérer la question, réfléchir (via mémoires OpenViking + projets en cours), et décider s'il répond lui-même ou escalade vers l'utilisateur. Problématique connue : « je ne sais pas si l'API session renvoie la question » — il faut investiguer la meilleure voie.
- Retour d'investigation (Hermes, 2026-12-02, sur la v2 locale v2.4.3): le service actif (http://127.0.0.1:49374) expose `session.form.list --param sessionID=<id>` (retourne `{"data": []}` sans questions) et `session.list` (liste complète des sessions avec agent, stade, outcome, tokens). `question` n'existe pas comme opération (not found) ; `form` écrase `question` en v2.
- Voie retenue: polling/event-driven via le service v2 (`session.form.*`) + événements, avec escalade vers l'utilisateur si la réflexion échoue. Vérifier le contrat exact (create/pending/respond) sur un ask-user réel.
- Résultats empiriques (2026-12-04, service local v2.4.3, répertoire jetable):
  - **lecture** : `session.form.list --param sessionID=<id>` → `{"data": [{id, sessionID, title, metadata: {kind, tool}, fields: [{key, title, description, type, options, custom}]}]}` — fonctionne, retourne la form pending complète.
  - **écriture (résolution)** : `session.form.reply --param sessionID=<id> --param formID=<frm_id> --data '{"answer": {"q0": "Red"}}'` → succès, form disparaît ensuite de `session.form.list`.
  - Un ask-user réel a été posé (agent build, répertoire jetable) : "Which color do you prefer, red or blue?" — Hermes a lu la form via `session.form.list`, y a répondu via `session.form.reply`, et l'agent a réussi (outcome succeeded, title "Trivial ask-user test question").
- Statut: **tranché** — voie `session.form.*` complète (lecture + écriture) sur la v2.4.3.
