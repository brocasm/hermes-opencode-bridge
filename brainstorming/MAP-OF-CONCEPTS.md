---
title: Map of concepts — hermes-opencode-bridge
updated: 2026-12-02
status: consolidé (audit ajouté — en attente validation)
notes_count: 5
sources_count: 5
---

# Map of concepts — hermes-opencode-bridge

## Thèmes

### Objet du bridge
- [[bridge-objective]] — plugin Python Hermes pour orchestrer OpenCode (sessions, ask-user, GSD)

### Socle technique
- [[opencode-v2-api]] — API OpenCode v2 (v2.4.3 locale)

### Périmètre
- [[features-scope]] — lister sessions, répondre aux ask-user, démarrer sessions, piloter GSD
- [[plugin-shape]] — plugin Python Hermes (brownfield léger), Hermes = orchestrateur, GSD = exécution

## Liens entre notes

- [[bridge-objective]] → [[features-scope]] : l'objectif se traduit en périmètre fonctionnel
- [[opencode-v2-api]] → [[features-scope]] : les fonctionnalités dépendent des formes v2 (`form.*`, `session.form.*`)
- [[features-scope]] → [[plugin-shape]] : le périmètre se construit sur le plugin Hermes
- [[plugin-shape]] → [[opencode-v2-api]] : le plugin doit parler à l'API v2, pas au CLI seule

## Questions ouvertes / zones floutes

1. **Ask-user — tranché (2026-12-04)** : lecture (`session.form.list`) + écriture (`session.form.reply`) vérifiées sur un cas réel. Voir interview/q01-form-ask-user.md.
2. **Pilotage GSD — tranché (2026-12-02)** : Hermes pilote seulement le lancement + vérifie l'état des phases (ex. review-plan lancé ?) + délègue une nouvelle session OpenCode si une étape attendue manque. Pas de pilotage granulaire interne. Voir interview/q02-piloting-gsd.md.
3. **Transport — tranché 2026-12-05** : **lancement** des sessions/agents via **herdr CLI (TUI mode)** — API pure cassée pour les sous-agents (bug #6573). **Pilotage** via HTTP direct (`session.list`, `session.form.list/reply`, `event.subscribe`). Voir IDEA.md « Key decisions » point 2.
4. **Nom du package — tranché (2026-12-02)** : `hermes-opencode-bridge` pour le repo ET le plugin. Voir interview/q04-package-name.md.
5. **Stratégie de test — tranché (2026-12-02)** : tests réels sur l'installation réelle OpenCode v2, environnement jetable (dir ou container Docker selon mon choix). Voir interview/q05-test-strategy.md.

6. **Création de session — vérifié empiriquement (2026-12-04)** : `session.create` accepte `{agent, model: {providerID, id, variant}}`. Deux sessions vides laissées (pas d'API de suppression). Voir interview/q06-session-agent-choice.md.
7. **Résolution des commandes GSD — tranché (2026-12-04)** : `session.command` ({name, text}) fonctionne pour des appels one-shot ; la commande slash en prompt ne déclenche PAS le workflow GSD. Hermes résout et pilote côté Hermes. **Note 2026-12-05** : pour les lancements GSD complets, herdr (TUI) est privilégié — sessions lancées via API pure se bloquent sur les sous-agents (bug #6573). Voir interview/q07-gsd-command-resolution.md.

## Zones grises d'audit (voir [[audit-gaps]])

1. Contract d'écriture `session.form.*` à valider empiriquement.
2. Forme exacte des événements v2 (event.subscribe streaming bloqué, event.list inexistant).
3. Consentement / permissions — vérifier que le bridge ne contourne pas les prompts de consentement.
4. Comment détecter qu'une étape GSD attendue (ex. review-plan) a été lancée.
5. Mémoires OpenViking côté bridge — scope de la réflexion ask-user.
6. Mode de test local vs container Docker — à trancher.
7. Lancement herdr vs API — tranché 2026-12-05 : herdr (TUI) pour les lancements ; API pour le pilotage. CLI fallback pour les appels 1 coup.
8. Gestion d'erreur / arrêt / disconnect.

## Prochaine étape

Consolider + valider la map, puis fabriquer IDEA.md pour l'init GSD. Pas d'init GSD tant que la map n'est pas validée.
