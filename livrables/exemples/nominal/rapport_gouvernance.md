# Rapport de gouvernance et de traçabilité des décisions algorithmiques

## Résumé exécutif

L'audit porte sur 200 décisions. Le journal est intègre. Résultats : 0 non-conformités, 0 anomalies. Aucune action corrective n'est requise.

- Décisions auditées : **200**
- Période : 2026-12-01T08:00:00+00:00 -> 2026-12-01T11:19:00+00:00
- Modèle(s) : credit-scoring-v2.3.1
- Intégrité du journal : **VALIDE** (chaîne et ancre valides)
- Non-conformités : **0** | Anomalies : **0**

## 1. Orchestration des agents

| # | Agent | Mission | Mode | Routage | Justification |
|---|---|---|---|---|---|
| 1 | Journaliseur | Journalisation | règles | règle | Aucune décision journalisée |
| 2 | Vérificateur-Conformité | Contrôle de conformité | règles | règle | Vérifier la conformité des décisions journalisées |
| 3 | Détecteur-Anomalies | Détection d'anomalies | règles | règle | Rechercher des anomalies statistiques et d'intégrité |
| 4 | Rédacteur-Documentation | Rapport d'audit | règles | règle | Aucun problème : enquête et correctifs ignorés |

Missions non exécutées : Enquête sur les cas graves, Recommandations correctives.

### Les agents

| Agent | Rôle | Objectif | Outils |
|---|---|---|---|
| Journaliseur | Greffier du journal d'audit | Enregistrer chaque décision de façon infalsifiable et prouver que le journal est intègre. | journaliser_decisions, verifier_chaine |
| Vérificateur-Conformité | Contrôleur de conformité (AI Act, NIST AI RMF) | Identifier les non-conformités puis proposer les actions correctives. | verifier_conformite, generer_recommandations |
| Détecteur-Anomalies | Analyste des comportements anormaux | Repérer les anomalies et en rechercher les causes probables sur les cas les plus graves. | detecter_anomalies, lister_cas_prioritaires, inspecter_decision |
| Rédacteur-Documentation | Rédacteur du rapport d'audit | Produire un rapport fidèle aux résultats, y compris les échecs. | rediger_rapport |

### Échanges entre agents

| # | De | À | Type | Mission |
|---|---|---|---|---|
| 1 | Orchestrateur | Journaliseur | tache | Journalisation |
| 2 | Journaliseur | Orchestrateur | resultat | Journalisation |
| 3 | Journaliseur | Vérificateur-Conformité | transmission | Journalisation |
| 4 | Journaliseur | Détecteur-Anomalies | transmission | Journalisation |
| 5 | Orchestrateur | Vérificateur-Conformité | tache | Contrôle de conformité |
| 6 | Vérificateur-Conformité | Orchestrateur | resultat | Contrôle de conformité |
| 7 | Vérificateur-Conformité | Détecteur-Anomalies | transmission | Contrôle de conformité |
| 8 | Orchestrateur | Détecteur-Anomalies | tache | Détection d'anomalies |
| 9 | Détecteur-Anomalies | Orchestrateur | resultat | Détection d'anomalies |
| 10 | Détecteur-Anomalies | Vérificateur-Conformité | transmission | Détection d'anomalies |
| 11 | Orchestrateur | Rédacteur-Documentation | tache | Rapport d'audit |
| 12 | Rédacteur-Documentation | Orchestrateur | resultat | Rapport d'audit |

## 2. Conformité par règle

| Règle | Intitulé | AI Act | NIST AI RMF | Conformes | Taux |
|---|---|---|---|---|---|
| TR-01 | Journalisation : champs obligatoires | Art. 12 | MEASURE 2.8 / MANAGE 4.1 | 200/200 | 100.0% |
| TR-02 | Transparence : explication de la décision | Art. 13 | MEASURE 2.9 | 200/200 | 100.0% |
| TR-03 | Contrôle humain des décisions à haut risque | Art. 14 | GOVERN 3.2 | 200/200 | 100.0% |
| TR-04 | Exactitude / robustesse : confiance (seuil 0.55) | Art. 15 | MEASURE 2.5 | 200/200 | 100.0% |
| TR-05 | Gouvernance des données : sources déclarées | Art. 10 | MAP 2.3 / MEASURE 2.10 | 200/200 | 100.0% |
| TR-06 | Gestion des risques : classification | Art. 9 | GOVERN 1.4 / MAP 1.1 | 200/200 | 100.0% |

### Non-conformités (10 premières)

- Aucune.

## 3. Anomalies détectées

| ID | Entrée (seq) | Type | Gravité | Détail |
|---|---|---|---|---|
| - | - | - | - | Aucune |

Synthèse : RAS

## 4. Inspection de décisions (span_id)

Aucune inspection nécessaire.

## 5. Recommandations correctives

Aucune action corrective requise.

### Décisions nécessitant une intervention humaine

Aucune.

## 6. Alignement NIST AI RMF

| Fonction | Objet | Couverture |
|---|---|---|
| GOVERN | Politiques, rôles et supervision humaine | TR-03, TR-06 |
| MAP | Contexte, classification des risques, données | TR-05, TR-06 |
| MEASURE | Exactitude, explicabilité, transparence | TR-01, TR-02, TR-04 |
| MANAGE | Surveillance post-déploiement, réponse aux incidents | Détecteur-Anomalies, journal chaîné, recommandations |

## 7. Traçabilité technique

- Chaque décision = 1 span OpenTelemetry (`traces.jsonl`) relié à son entrée du journal par `trace_id` et `span_id`.
- Chaque agent, chaque outil et chaque décision de routage du superviseur génère aussi un span.
- Journal `journal.jsonl` : SHA-256 chaîné + ancre (`journal.anchor.json`) contre la troncature.
- Interventions des agents : registre chaîné `agents.jsonl`. Interventions humaines : registre chaîné du dossier de données.
- Données personnelles : seules des empreintes (`inputs_hash`) sont journalisées.

## 8. Limites

Mapping réglementaire indicatif, à valider par un juriste ; il ne vaut pas certification.

Le chaînage détecte les modifications partielles, pas un attaquant capable de réécrire à la fois le journal et son ancre (et le registre). En production : signer l'ancre avec une clé détenue ailleurs, ou la déposer dans un stockage externe en écriture unique (WORM, service d'horodatage tiers).

Le contrôle des résumés rédigés par un LLM est partiel : ils doivent être relus.
