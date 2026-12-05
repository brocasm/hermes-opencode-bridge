# q05 — Stratégie de test

- Date: 2026-12-02
- Question: smoke tests CLI uniquement, ou vrai serveur v2 en local ?
- Réponse (Mathieu): pas d'installation séparée. On fait directement des tests réels sur l'installation réelle (OpenCode v2), en faisant attention de travailler dans un environnement de tests. OpenCode va être envoyé travailler dans un répertoire jetable. Si besoin, on peut créer un environnement de tests dans un container Docker où on installe OpenCode. Ça va aussi. Choix Hermes : local ou container — mon choix.
- Voie retenue: tests réels sur l'installation réelle OpenCode v2. Hermès pilote OpenCode dans un répertoire jetable (repo temporaire). Si un vrai bac de tests est nécessaire, un container Docker dédié sera créé. Choix local vs container laissé à Hermes.
- Statut: tranché.
