# 00-log — Interview

- q01 (2026-12-04, tranché) — Ask-user : lecture + écriture vérifiées empiriquement sur un cas réel. Voir q01-form-ask-user.md.
- q02 (2026-12-02, tranché) — Pilotage GSD : lancement + vérification d'état + délégation si une étape attendue manque (voir q02-piloting-gsd.md).
- q03 (2026-12-02, tranché) — Transport : HTTP d'abord, fallback CLI / herdr (voir q03-transport.md).
- q04 (2026-12-02, tranché) — Nom du package : hermes-opencode-bridge (repo + plugin). Voir q04-package-name.md.
- q05 (2026-12-02, tranché) — Stratégie de test : tests réels sur l'installation réelle, environnement jetable (dir ou container Docker selon mon choix) (voir q05-test-strategy.md).
- q06 (2026-12-04, partiellement tranché) — Création de session : contrat `session.create` vérifié empiriquement ({agent, model:{providerID,id,variant}}). Voir q06-session-agent-choice.md.
- q07 (2026-12-04, tranché) — Résolution des commandes GSD : `session.command` ({name, text}) fonctionne ; la commande slash en prompt ne déclenche pas le workflow. Voir q07-gsd-command-resolution.md.
