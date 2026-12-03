# AI Governance Platform : gouvernance et traçabilité des décisions algorithmiques (multi-agents)

Quatre agents coordonnés par un **orchestrateur** qui choisit les missions selon l'état de l'audit.
Chaque agent peut être un **LLM local (Ollama) avec tool calling** ; sans LLM, un **mode règles** exécute les mêmes outils.

## Architecture
```
Orchestrateur (routage conditionnel, LLM ou règles)
 ├─ Journaliseur             journalisation : journal chaîné SHA-256 + ancre + 1 span OTel / décision
 ├─ Vérificateur-Conformité  contrôle : 6 règles AI Act / NIST AI RMF
 │                           recommandations (SI problèmes, après la détection) : P0..P3
 ├─ Détecteur-Anomalies      détection : z-score robuste, dérive, doublons, intégrité
 │                           enquête (SI problèmes) : inspection par decision_id / span_id
 └─ Rédacteur-Documentation  rapport d'audit (résumé exécutif rédigé par le LLM)
```
- **Missions** : `journalisation → conformite → anomalies → [enquete, recommandations] → rapport`. Sans problème, les deux missions entre crochets sont ignorées. Quand deux missions sont possibles, le LLM choisit l'ordre ; les **garde-fous** imposent les étapes obligatoires.
- **LangGraph** (`gov/graph.py`) : un nœud orchestrateur, un nœud par mission, arêtes conditionnelles. L'état du graphe conserve missions faites, erreurs, étapes et file de revue. `Supervisor.run(pause_humaine=True)` interrompt le graphe avant la validation humaine et `resume()` le reprend ; l'interface, elle, supervise après l'audit (registre persistant).
- **Agents explicites** : rôle, objectif, instructions, outils et contexte (`gov/agents.py`). Seuls les outils de la mission en cours sont autorisés.
- **Échanges** : chaque tâche, résultat et transmission est un message validé par Pydantic (`gov/schemas.py`), visible dans l'interface et le rapport.
- **Validation** : un écart de schéma dans une décision est signalé, jamais corrigé ni rejeté.
- **Outils** déterministes (vérifiables) ; le LLM raisonne et résume, il ne produit pas les preuves.
- Chaque agent, outil, message et décision de routage génère un **span OpenTelemetry**.

## Installation
```bash
python -m pip install -r requirements.txt
```

## Lancer
```bash
python main.py                                   # scénario incident_complet, mode règles
python main.py --scenario nominal                # aucun problème : agents ignorés
python main.py --scenario troncature_journal
python main.py --input exemples/decisions_exemple.csv     # import de vos données
python -m streamlit run app.py                   # interface web GovernAI : http://localhost:8501
python -m pytest -q                              # tests
```
Scénarios : `incident_complet, nominal, derive_modele, non_conformite_ai_act, pic_latence, doublons, horodatage_incoherent, falsification_journal, troncature_journal`.
Attaques simulées (`--tamper`) : `modification, suppression_fin, suppression_milieu`.

## Interface GovernAI
**GovernAI — Intelligent AI Governance & Observability Platform.** *Trace every decision. Govern every action. Trust your AI.*

| Catégorie | Pages |
|---|---|
| Overview | Executive Dashboard, Multi-Agent Architecture |
| Governance | Decision Explorer, Compliance Center, Risk Management, Human Oversight |
| Observability | OpenTelemetry Explorer, Agent Activity, Anomaly Detection, Audit Trail |
| Demonstration | Audit Simulation Lab |
| Reporting | Audit Reports, Audit History, System Settings |

- Toutes les pages lisent l'audit **enregistré** choisi dans la barre supérieure (le plus récent par défaut).
- « Launch Governance Audit » : scénario ou import CSV / JSON / JSONL ; seuils et LLM dans *System Settings*.
- Code : `ui/views/` (pages), `ui/data.py` (lecture d'un audit), `ui/components.py`, `ui/theme.py`, `ui/graph.py` (graphe), `.streamlit/config.toml` (thème). Aucune dépendance Python ajoutée.
- Les polices Inter et JetBrains Mono viennent de Google Fonts : hors ligne, les polices du système les remplacent.

Non implémenté : authentification (profil local seulement), thème clair, spans OpenTelemetry dédiés aux appels LLM, Isolation Forest dans le pipeline (comparaison hors ligne uniquement), persistance des réglages entre sessions, mise à jour en temps réel entre plusieurs utilisateurs.

## Persistance et supervision humaine
Chaque audit est conservé dans `data/runs/<id>/` (aucun journal n'est écrasé) ; décisions, résultats et file de revue sont dans `data/gouvernance.db`.

Sont placés dans la file : problèmes d'intégrité, anomalies de gravité critique ou haute, refus à haut risque sans revue (TR-03), confiance faible sans revue (TR-04). Dans l'interface (page « Human Oversight »), un humain **valide**, **rejette** ou **demande une investigation**, avec auteur et commentaire ; la date est ajoutée automatiquement.

Chaque intervention est ajoutée à un registre chaîné (`data/registre.jsonl`), qui contient aussi l'empreinte de chaque audit : une altération du registre, de la base, du journal ou du registre des agents est signalée, et l'écriture est refusée si le registre n'est plus fiable.

> **Format du journal** : le hachage couvre désormais `seq`, `recorded_at`, `trace_id`, `span_id` et la décision. Les journaux produits par la version initiale ne sont plus vérifiables.

## Anomalies
Chaque anomalie porte un identifiant, une description, une gravité et une recommandation : valeurs aberrantes (z-score robuste), dérive des taux (écart minimal **et** test exact de Fisher corrigé du nombre de fenêtres), données manquantes ou incohérentes, agent inhabituel, donnée personnelle dans le texte libre, doublons, horodatage, intégrité. Les comportements des agents de gouvernance (outil bloqué, échec, boucle, résumé écarté) sont signalés à part.

## Sécurité et limites de l'intégrité
- Le chaînage SHA-256 et l'ancre détectent une modification, une suppression ou une troncature. Ils **ne détectent pas** un attaquant qui réécrit le journal, son ancre et le registre. Pour la production : signature de l'ancre (clé HMAC ou asymétrique conservée sur un autre système) ou dépôt dans un stockage externe en écriture unique / horodatage tiers.
- Le journal conserve la décision telle que reçue. L'interface masque courriels, téléphones, IBAN, numéros de carte et de sécurité sociale (détection par motifs, non exhaustive) ; le LLM ne reçoit pas le champ `explanation`. Le dossier `data/` et les fichiers téléchargés contiennent les données brutes : restreindre leur accès.
- Aucune clé API n'est nécessaire (LLM local). Si un fournisseur distant est ajouté, placer la clé dans `.env` (ignoré par Git).
- Le résumé rédigé par un LLM est contrôlé (nombres inconnus, contradictions sur l'intégrité, les constats ou les échecs) ; en cas de problème, le résumé déterministe est utilisé.

## Activer le LLM local (Ollama)
1. Installer Ollama : https://ollama.com puis lancer `ollama serve` (si le service ne tourne pas).
2. Télécharger un modèle compatible *tool calling* : `ollama pull qwen2.5:3b` (ou `llama3.1`, `qwen2.5:7b` avec plus de mémoire).
3. Lancer : `python main.py --llm --model qwen2.5:3b` ou l'activer dans la page *System Settings*.

**Mode rapide** (recommandé sur CPU) : `python main.py --llm --rapide` : le LLM ne rédige que le résumé exécutif. Sans `--rapide`, chaque agent utilise le LLM.

Si Ollama ou le modèle est absent, le système bascule en mode règles. La page *Agent Activity* indique le mode de chaque étape : `llm`, `llm+garde-fou` ou `règles`.

**Essai réel** (qwen2.5:3b, CPU 20 cœurs, sans GPU) : les 6 missions s'exécutent avec appels d'outils, sans erreur, en 3 min 30 à 4 min 30 par audit (environ 20 s en mode rapide). Un garde-fou a complété l'enquête. Le texte produit par ce petit modèle contient parfois des inexactitudes (ex. une rupture de chaîne rattachée à la règle TR-03, une priorité P0 présentée comme P1) que le contrôle automatique ne détecte pas toutes : **les constats font foi, pas la prose**.

## Format d'import (CSV / JSON / JSONL)
Colonnes reconnues (FR/EN) : `decision_id, timestamp, agent, model_version, inputs_hash, data_sources, risk_level, outcome, confidence, latency_ms, explanation, human_review`.
Les colonnes absentes ne sont pas inventées : elles sont signalées comme non-conformités (Art. 12/13/14). Exemples dans `exemples/`.

## Livrables
`livrables/` : rapport académique (PDF), présentation, scénario de démonstration, guide, matrice de conformité, résultats d'évaluation et de tests, exemples de journaux, traces et rapports. `scripts/construire_documents.sh` reconstruit les PDF (pandoc, weasyprint, LibreOffice).

## Limites
- Mapping réglementaire indicatif, à valider par un juriste (références NIST à vérifier dans le texte officiel).
- L'ancre anti-troncature est locale : en production, la stocker hors du journal (WORM, signature, service tiers).
- Les résumés rédigés par un LLM doivent être relus (voir l'essai réel ci-dessus). Les tests automatiques utilisent un faux LLM.
