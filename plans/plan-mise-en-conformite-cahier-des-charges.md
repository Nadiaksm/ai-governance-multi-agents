# Plan : mise en conformité du projet avec le cahier des charges

Projet d'examen « IA Agentique » : **agent de gouvernance et de traçabilité des décisions algorithmiques multi-agents**.

Ce plan est conçu pour être exécuté dans une nouvelle session, sans autre contexte.

## Exécution (3 décembre 2026)

Réponses de la phase 0 : rendu dans moins d'une semaine ; 4 agents ; LangGraph. Ordre suivi : 1, 3, 6, 2, 4, 5, 7.
Commits locaux, une branche empilée par phase, rien de poussé ; la dernière, `phase-7-livrables`, contient tout. `main` est inchangée.
La carte du code et la liste des bugs ci-dessous décrivent l'état **avant** exécution.

Reste à faire : noms des auteurs dans le rapport et la présentation ; vérification des références juridiques ; fusion dans `main`.

## 0. À lire avant de commencer

### État au 3 décembre 2026

- Dépôt : `https://github.com/kappa20/ai-governance-multiagent.git` (privé), branche `main`, premier commit `d875ac9`.
- 22 tests passent. Huit bugs ont été corrigés (voir « Ne pas régresser »).
- Fonctionne : journal chaîné SHA-256 avec ancre, 6 règles de conformité, détection statistique d'anomalies, spans OpenTelemetry exportés en JSONL, rapport Markdown, interface Streamlit, CLI, 7 scénarios.
- **Jamais testé** : le mode LLM avec un vrai Ollama (Ollama est installé, serveur éteint ; environ 3 Go de RAM libres lors de la vérification).

### Carte du code

| Fichier | Rôle |
|---|---|
| `main.py` | Fonction `run()` et CLI |
| `app.py` | Interface Streamlit |
| `gov/supervisor.py` | Routage conditionnel des agents |
| `gov/agents.py` | Boucle LLM avec outils, garde-fous, mode règles |
| `gov/tools.py` | Outils déterministes de chaque agent |
| `gov/journal.py` | Journal chaîné et vérification d'intégrité |
| `gov/compliance.py` | Règles TR-01 à TR-06 |
| `gov/anomaly.py` | Détection d'anomalies |
| `gov/remediation.py`, `gov/inspector.py`, `gov/docs.py` | Recommandations, inspection, rapport |
| `gov/demo_system.py`, `gov/scenarios.py`, `gov/tamper.py` | Données synthétiques, scénarios, attaques simulées |
| `gov/loader.py`, `gov/llm.py`, `gov/telemetry.py`, `gov/state.py` | Import, client Ollama, traces, état partagé |

### Environnement

Le dossier `venv/` vient de Windows et ne fonctionne pas sous Linux. Ne pas le modifier. Créer `.venv` (déjà ignoré par Git) :

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m streamlit run app.py
```

### Règles de travail

- Code, interface, rapport et messages en **français**. Fins de ligne LF, UTF-8.
- Une branche Git par phase ; `main` doit rester prête pour une démonstration.
- Ne pas commiter ni pousser sans demande explicite.
- Ajouter des tests pour chaque fonctionnalité et lancer toute la suite avant de déclarer une tâche terminée.
- Les contrôles cryptographiques et de conformité restent **déterministes** : le LLM ne produit jamais les preuves.
- Ne pas présenter le mapping réglementaire comme une certification juridique.

### Ne pas régresser

1. L'échec d'un agent est enregistré et le processus continue en mode dégradé.
2. Un contrôle non exécuté n'est jamais affiché comme « 0 problème » ni « journal valide ».
3. Un appel d'outil non autorisé est bloqué et journalisé.
4. Les dérives des taux de refus **et** d'accord sont détectées.
5. Une ancre absente ou illisible, ou une ligne corrompue, invalide le journal sans planter.
6. L'attaque « aucune » annule celle du scénario.
7. Le rapport liste tous les agents exécutés.
8. `Anomaly.seq` est le numéro d'entrée du journal, pas une position dans la liste.

## Phase 0 : décisions à confirmer avec l'utilisateur

Poser ces questions **avant** de coder la phase 1.

- [x] Quelle est la date de l'examen ou du rendu ?
- [x] L'enseignant impose-t-il exactement **4 agents** ? (Le sujet en cite 4, le code en a 6 plus un superviseur.)
- [x] **LangGraph** est-il obligatoire ? (Le sujet le liste parmi les technologies « proposées ».)

Recommandation : 4 agents et LangGraph. Si la date est proche, faire la phase 3 (persistance et supervision humaine) et la phase 6 (évaluation) avant la migration LangGraph.

## Phase 1 : architecture à 4 agents

Agents visés : Journaliseur, Vérificateur-Conformité, Détecteur-Anomalies, Rédacteur-Documentation, coordonnés par un orchestrateur.

- [x] Transformer Enquêteur en outils du Détecteur-Anomalies (`lister_cas_prioritaires`, `inspecter_decision`).
- [x] Rattacher les recommandations (Correctif) au Vérificateur-Conformité. Attention : elles portent aussi sur les anomalies, donc elles doivent être générées après la détection (étape distincte du même agent).
- [x] Conserver le routage conditionnel : pas d'enquête ni de correctifs sans problème.
- [x] Pour chaque agent, rendre explicites : rôle, objectif, instructions, outils, contexte, messages échangés.
- [x] Valider avec Pydantic les décisions et les données échangées entre agents.
- [x] Mettre à jour `README.md`, `app.py`, le rapport et les tests.

**Terminé quand** : les 4 agents s'exécutent dans tous les scénarios, les échanges entre eux sont visibles, et les tests passent.

## Phase 2 : orchestration LangGraph

- [x] Remplacer la boucle de `gov/supervisor.py` par un graphe LangGraph avec les mêmes garde-fous.
- [x] Gérer les dépendances, les erreurs et la mémoire de l'audit dans l'état du graphe.
- [x] Prévoir un point d'interruption pour la validation humaine (phase 3).
- [x] Garder le mode règles fonctionnel sans LLM.

**Terminé quand** : les mêmes scénarios donnent les mêmes constats qu'avant la migration.

## Phase 3 : persistance et supervision humaine

### Persistance
- [x] Stocker décisions, résultats et exécutions dans SQLite, en gardant l'export JSONL.
- [x] Ne plus écraser le journal à chaque exécution (`Journaliseur.__init__` l'ouvre en mode `w`) et ne plus supprimer les anciens résultats dans `app.py`.
- [x] Journaliser les interventions des agents et horodater l'enregistrement.
- [x] Conserver la source des décisions, nécessaire pour nommer les décisions disparues (`_missing_ids` dans `gov/remediation.py`).

### Supervision humaine (le plus gros manque)
- [x] File des décisions à examiner (critiques, à haut risque sans revue, faible confiance, anomalies graves).
- [x] Actions : valider, rejeter, demander une investigation, avec commentaire, auteur et date.
- [x] Journaliser chaque intervention dans une chaîne vérifiable, sans modifier les entrées existantes.
- [x] Ajouter au rapport la liste des décisions nécessitant une intervention.

**Terminé quand** : une intervention survit au redémarrage de l'application et toute altération est détectée.

## Phase 4 : anomalies, intégrité, sécurité

- [x] Donner à chaque anomalie un identifiant, une description, une gravité et une recommandation.
- [x] Détecter les données manquantes ou incohérentes et les comportements inhabituels des agents.
- [x] Réduire les fausses alertes de dérive. Mesure actuelle sur données normales : 5/100 exécutions (50 décisions), 6/100 (200), 3/30 (1000). Piste : test statistique ou taille minimale d'échantillon au lieu du seuil fixe de 0,25.
- [x] Ajouter des scénarios « doublons » et « horodatage incohérent ».
- [x] Étendre le hachage à `seq`, `trace_id` et `span_id` (seule la décision est couverte aujourd'hui). Ce changement rend les anciens journaux incompatibles : le documenter.
- [x] Documenter les limites du chaînage (un attaquant pouvant réécrire journal et ancre n'est pas détecté) et proposer signature ou stockage externe.
- [x] Protéger les informations sensibles (texte libre comme `explanation`) et les clés API (`.env`).
- [x] Vérifier que le résumé rédigé par le LLM ne contredit pas les résultats ; sinon utiliser le résumé déterministe.
- [x] Tester le mode LLM avec un vrai Ollama (`ollama serve`, modèle compatible avec les outils). Gemini est une alternative.

## Phase 5 : interface Streamlit

Modules demandés par le sujet :

- [x] **Tableau de bord** : total, décisions conformes, taux de conformité, anomalies, décisions critiques, intégrité, performances.
- [x] **Agents** : une carte par agent (statut, mission, outils, historique, échanges).
- [x] **Traçabilité** : recherche, filtres, métadonnées, chaîne de traçabilité, vérification d'intégrité, clic sur une ligne pour inspecter.
- [x] **Conformité** : règles, résultats, références, gravité des violations, recommandations.
- [x] **Anomalies** : liste, gravité, graphiques, simulation de scénarios.
- [x] **OpenTelemetry** : arbre ou chronologie des spans, identifiants, attributs, durée, statut, export.
- [x] **Supervision humaine** : interface de la phase 3.
- [x] **Rapports** : téléchargement du rapport et des données (ZIP, PDF).

Améliorations visuelles :

- [x] Navigation latérale au lieu de 8 onglets.
- [x] Graphiques Plotly (taux de refus, confiance, latence avec seuils et anomalies). Corriger le graphique actuel surdimensionné et l'axe qui commence à -60.
- [x] Colonnes en français, badges de gravité et de priorité, texte des recommandations non tronqué.
- [x] Table des traces lisible (aujourd'hui surtout des `None`).
- [x] Bouton de démonstration de falsification montrant le maillon rompu.

## Phase 6 : évaluation expérimentale

Scénarios attendus, chacun avec un test :

| Scénario | Résultat attendu |
|---|---|
| Décision normale | Journalisation et contrôles validés |
| Justification absente | Non-conformité |
| Source de données absente | Alerte de traçabilité |
| Décision dupliquée | Anomalie |
| Latence excessive | Alerte de performance |
| Décision critique sans supervision | Demande de vérification humaine |
| Journal modifié | Échec de l'intégrité |
| Hausse du taux de refus | Dérive détectée |
| Erreur d'un agent | Erreur enregistrée, processus sécurisé |
| Outil non autorisé | Bloqué et journalisé |
| Rapport | Fidèle aux résultats |

Mesures :

- [x] Précision, rappel, F1-score sur des scénarios annotés (plusieurs graines).
- [x] Taux de détection des non-conformités injectées et taux de faux positifs.
- [x] Couverture des règles et complétude des traces.
- [x] Temps moyen par agent et surcoût de la journalisation et de l'observabilité.
- [x] Fiabilité des rapports.
- [x] Comparaison avec Isolation Forest (scikit-learn, facultatif mais intéressant).
- [x] Script reproductible produisant tableaux et graphiques.

## Phase 7 : livrables

- [x] Matrice de conformité : règle, objectif, référence (AI Act art. 9 à 15, NIST GOVERN / MAP / MEASURE / MANAGE), mécanisme de vérification, preuves, applicabilité selon la classification du système.
- [x] Jeu de données de démonstration, journaux, traces et rapports d'exemple.
- [x] Guide d'installation et d'utilisation.
- [x] Résultats des tests et de l'évaluation.
- [x] Rapport académique détaillé (**à livrer en PDF**).
- [x] Présentation et scénario de démonstration en direct.
- [ ] Facultatif, en dernier : Jaeger et Docker. **Non fait.**

## Petits nettoyages

- [x] Supprimer le dossier vide `{gov,tests}`.
- [x] Retirer la fonction inutile `default_summary_text` dans `gov/docs.py`.
- [x] Échapper le caractère `|` dans les tableaux du rapport.
