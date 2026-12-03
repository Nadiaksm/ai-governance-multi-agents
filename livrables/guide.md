---
title: "Guide d'installation et d'utilisation"
lang: fr
---

# Installation

Python 3.10 ou plus. Le dossier `venv/` du dépôt vient de Windows : ne pas l'utiliser sous Linux.

```bash
python3 -m venv .venv
. .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
```

Évaluation (facultatif) : `pip install -r requirements-eval.txt` puis `python scripts/evaluation.py`.

# Lancement

```bash
python -m streamlit run app.py          # interface web : http://localhost:8501
python main.py --scenario incident_complet
python main.py --input exemples/decisions_exemple.csv
python main.py --llm --rapide           # résumé rédigé par un LLM local
```

Options utiles : `--data` (dossier de persistance, défaut `data/`), `--out` (dossier de sortie, qui doit être vide d'audit), `--tamper modification|suppression_fin|suppression_milieu`, `--n`, `--model`, `--host`.

# Utiliser l'interface

1. Dans la barre latérale, choisir un scénario ou importer un fichier CSV, JSON ou JSONL, puis **Lancer l'audit**.
2. **Tableau de bord** : volumes, conformité, anomalies, intégrité, performances.
3. **Agents** : mission, outils, historique et messages de chaque agent.
4. **Traçabilité** : recherche, filtres, clic sur une ligne pour le dossier complet, démonstration de falsification.
5. **Conformité** et **Anomalies** : constats, gravité, recommandations, graphiques.
6. **OpenTelemetry** : chronologie et attributs des spans.
7. **Supervision humaine** : choisir un audit, un élément, saisir auteur et commentaire, valider, rejeter ou demander une investigation.
8. **Rapports** : PDF, Markdown, ZIP.

# Mode LLM

`ollama serve`, puis `ollama pull qwen2.5:3b`. Sans serveur ou sans modèle, le système passe en mode règles.

# Données produites

`data/gouvernance.db`, `data/registre.jsonl` et son ancre, `data/runs/<id>/`. Sauvegarder le dossier entier ; il contient les décisions brutes, à protéger.

# Dépannage

| Message | Cause et remède |
|---|---|
| « contient déjà un audit » | Le dossier `--out` a déjà un journal : en choisir un autre |
| « registre non fiable, écriture refusée » | Le registre ou la base a été altéré : restaurer le dossier `data/` depuis une sauvegarde |
| « Ollama injoignable » | Lancer `ollama serve` ; l'audit continue en mode règles |
