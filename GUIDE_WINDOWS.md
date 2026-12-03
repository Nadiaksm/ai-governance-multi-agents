# GovernAI : guide d'installation et d'utilisation sous Windows

*Trace every decision. Govern every action. Trust your AI.*
Équipe : Majda Chouiekh & Nadia El Kasmi

Toutes les commandes se tapent dans **PowerShell** (menu Démarrer, puis « PowerShell »).

## 1. À installer une seule fois

| Logiciel | Lien | À savoir |
|---|---|---|
| Python **3.11 ou plus** | https://www.python.org/downloads/windows/ | Cochez **« Add python.exe to PATH »** sur le premier écran |
| Git | https://git-scm.com/download/win | Gardez les options par défaut |

Fermez puis rouvrez PowerShell, et vérifiez :

```powershell
python --version
git --version
```

## 2. Récupérer le projet

Le dépôt GitHub est **privé** : votre compte GitHub doit avoir été ajouté comme collaborateur
(le propriétaire le fait dans *Settings → Collaborators*). Git ouvrira une fenêtre de connexion.

```powershell
cd $HOME\Documents
git clone -b refonte-ui-governai https://github.com/kappa20/ai-governance-multiagent.git
cd ai-governance-multiagent
```

> L'option `-b refonte-ui-governai` est nécessaire tant que la nouvelle interface n'est pas fusionnée dans `main`.
> Après la fusion, retirez-la.

## 3. Installer les dépendances

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Une fois l'environnement activé, `(.venv)` apparaît au début de la ligne.

Si PowerShell refuse l'activation (« l'exécution de scripts est désactivée »), tapez ceci puis recommencez :

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

N'utilisez pas un ancien dossier `venv` copié d'un autre ordinateur : créez toujours le vôtre.

## 4. Lancer l'application

```powershell
python -m streamlit run app.py --server.address localhost
```

Le navigateur s'ouvre sur http://localhost:8501. Au premier lancement, Streamlit peut demander une adresse
e-mail : appuyez simplement sur Entrée.

- Gardez la fenêtre PowerShell ouverte ; **Ctrl + C** arrête l'application.
- Lancez toujours la commande **depuis le dossier du projet**.
- Gardez `--server.address localhost` : l'application n'a pas d'authentification.

### Les fois suivantes

```powershell
cd $HOME\Documents\ai-governance-multiagent
.\.venv\Scripts\Activate.ps1
git pull
pip install -r requirements.txt
python -m streamlit run app.py --server.address localhost
```

## 5. Utiliser l'interface

1. Cliquez sur **Launch Governance Audit**. Le bouton de la barre supérieure permet de choisir un scénario
   ou d'importer un fichier CSV, JSON ou JSONL (exemples dans le dossier `exemples\`).
2. Parcourez les pages dans le menu de gauche. Elles affichent toutes l'audit choisi dans la barre supérieure.

| Page | À quoi elle sert |
|---|---|
| Executive Dashboard | Indicateurs, graphiques, dernières alertes |
| Multi-Agent Architecture | Graphe des agents ; cliquez sur un agent, ou « Rejouer les échanges » |
| Decision Explorer | Recherche, filtres, export ; cochez une ligne pour le dossier d'une décision |
| Compliance Center | Règles, correspondance AI Act / NIST AI RMF, recommandations |
| Risk Management | Exposition par niveau de risque et cas prioritaires |
| Human Oversight | Valider, rejeter ou demander une investigation (auteur et commentaire obligatoires) |
| OpenTelemetry Explorer | Waterfall des spans, filtres, export JSONL |
| Agent Activity | Missions, outils et messages de chaque agent |
| Anomaly Detection | Incidents, preuves, méthode de détection |
| Audit Trail | Chaîne SHA-256, vérification et simulation de falsification sur une copie |
| Audit Simulation Lab | Scénarios de démonstration avec incidents injectés |
| Audit Reports | Rapports PDF, Markdown, JSON, ZIP |
| Audit History | Tous les audits enregistrés |
| System Settings | Seuils, modèle de langage, nom de l'administrateur |

### Démonstration rapide

1. **Launch Governance Audit**, puis ouvrez *Executive Dashboard*.
2. *Multi-Agent Architecture* : « Rejouer les échanges ».
3. *Audit Trail* : « Simulate Tampering », observez le bloc compromis, puis « Restaurer ».
4. *Audit Simulation Lab* : choisissez « Agent Execution Failure », puis « Run Simulation ».
5. *Audit Reports* : téléchargez le PDF.

## 6. Modèle de langage local (facultatif)

Sans modèle, l'application fonctionne en **mode règles** : c'est suffisant pour la démonstration.

1. Installez Ollama : https://ollama.com/download/windows
2. Téléchargez le modèle (environ 2 Go) :

   ```powershell
   ollama pull qwen2.5:3b
   ```

3. Dans l'application : *System Settings* → « Utiliser un LLM local » → « Tester la connexion ».

Ollama démarre normalement tout seul sous Windows ; sinon, lancez `ollama serve` dans une autre fenêtre.
Sans carte graphique, un audit prend de quelques dizaines de secondes (mode rapide) à plusieurs minutes (mode complet).

## 7. Ligne de commande et tests (facultatif)

```powershell
$env:PYTHONUTF8 = "1"                      # évite les erreurs d'accents sous Windows
python main.py --scenario incident_complet
python main.py --input exemples\decisions_exemple.csv
python -m pytest -q
```

## 8. Problèmes fréquents

| Message ou symptôme | Solution |
|---|---|
| `python` n'est pas reconnu | Réinstallez Python en cochant « Add python.exe to PATH », ou essayez `py -3.11` à la place de `python` |
| `No matching distribution found for streamlit>=1.68` | Votre Python est trop ancien : installez la 3.11 ou plus, supprimez `.venv` et recommencez l'étape 3 |
| `No module named streamlit` | L'environnement n'est pas activé : `.\.venv\Scripts\Activate.ps1` |
| `File does not exist: app.py` | Vous n'êtes pas dans le dossier du projet (`cd ...\ai-governance-multiagent`) |
| `Repository not found` au clonage | Votre compte GitHub n'est pas collaborateur, ou vous êtes connecté avec un autre compte |
| Le port 8501 est déjà utilisé | Ajoutez `--server.port 8502` à la commande de lancement |
| « LLM injoignable » | Ollama n'est pas démarré ou le modèle n'est pas téléchargé (étape 6) |
| Polices différentes hors connexion | Normal : les polices viennent de Google Fonts |

## Données

Les audits sont conservés dans le dossier `data\`, créé sur votre ordinateur et non partagé par Git.
Ce dossier et les fichiers ZIP téléchargés contiennent les décisions **non masquées** : ne les diffusez pas.
