# q02 — Pilotage GSD : niveau de contrôle

- Date: 2026-12-02
- Question: Est-ce que Hermes pilote chaque phase du workflow GSD, ou seulement le lancement + event stream ?
- Réponse (Mathieu): Hermes ne pilote QUE le lancement du workflow. OpenCode gère le reste, y compris le patch des sous-agents. Hermes peut lancer la phase de plan ; une fois que la phase de plan est lancée, elle vérifie que la phase de review-plan a été lancée, et si ce n'était pas le cas, délègue une nouvelle session OpenCode pour faire le review du plan. Hermes est un petit orchestrateur externe qui vérifie que, selon les bonnes pratiques, chaque étape GSD a bien été effectuée.
- Voie retenue: Hermes = orchestrateur externe léger. Lancement de la phase + vérification de l'état via sessions/events + délégation d'une session OpenCode si une étape attendue (ex. review-plan) manque. Pas de pilotage granulaire des phases internes.
- Statut: tranché.
