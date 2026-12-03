# Rapport de gouvernance et de traçabilité des décisions algorithmiques

## Résumé exécutif

Le rapport d'audit révèle 200 décisions examinées, dont 5 non-conformités et 4 anomalies notables. Les recommandations comprennent 3 pour chaque catégorie P1, P2 et une seule pour P3. La chaîne de journal est valide avec un ancre, mais il y a des défauts dans les fichiers TR-02, TR-04, TR-03 et TR-05.

- Décisions auditées : **200**
- Période : 2026-12-01T08:00:00+00:00 -> 2026-12-01T11:19:00+00:00
- Modèle(s) : credit-scoring-v2.3.1, credit-scoring-v2.4.0-rc
- Intégrité du journal : **VALIDE** (chaîne et ancre valides)
- Non-conformités : **5** | Anomalies : **4**

## 1. Orchestration des agents

| # | Agent | Mission | Mode | Routage | Justification |
|---|---|---|---|---|---|
| 1 | Journaliseur | Journalisation | règles | règle | Aucune décision journalisée |
| 2 | Vérificateur-Conformité | Contrôle de conformité | règles | règle | Vérifier la conformité des décisions journalisées |
| 3 | Détecteur-Anomalies | Détection d'anomalies | règles | règle | Rechercher des anomalies statistiques et d'intégrité |
| 4 | Détecteur-Anomalies | Enquête sur les cas graves | règles | règle | Problèmes détectés : enquête et correctifs requis |
| 5 | Vérificateur-Conformité | Recommandations correctives | règles | règle | Problèmes détectés : enquête et correctifs requis |
| 6 | Rédacteur-Documentation | Rapport d'audit | llm | règle | Documentation finale |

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
| 11 | Orchestrateur | Détecteur-Anomalies | tache | Enquête sur les cas graves |
| 12 | Détecteur-Anomalies | Orchestrateur | resultat | Enquête sur les cas graves |
| 13 | Détecteur-Anomalies | Rédacteur-Documentation | transmission | Enquête sur les cas graves |
| 14 | Orchestrateur | Vérificateur-Conformité | tache | Recommandations correctives |
| 15 | Vérificateur-Conformité | Orchestrateur | resultat | Recommandations correctives |
| 16 | Vérificateur-Conformité | Rédacteur-Documentation | transmission | Recommandations correctives |
| 17 | Orchestrateur | Rédacteur-Documentation | tache | Rapport d'audit |
| 18 | Rédacteur-Documentation | Orchestrateur | resultat | Rapport d'audit |

## 2. Conformité par règle

| Règle | Intitulé | AI Act | NIST AI RMF | Conformes | Taux |
|---|---|---|---|---|---|
| TR-01 | Journalisation : champs obligatoires | Art. 12 | MEASURE 2.8 / MANAGE 4.1 | 200/200 | 100.0% |
| TR-02 | Transparence : explication de la décision | Art. 13 | MEASURE 2.9 | 198/200 | 99.0% |
| TR-03 | Contrôle humain des décisions à haut risque | Art. 14 | GOVERN 3.2 | 199/200 | 99.5% |
| TR-04 | Exactitude / robustesse : confiance (seuil 0.55) | Art. 15 | MEASURE 2.5 | 199/200 | 99.5% |
| TR-05 | Gouvernance des données : sources déclarées | Art. 10 | MAP 2.3 / MEASURE 2.10 | 199/200 | 99.5% |
| TR-06 | Gestion des risques : classification | Art. 9 | GOVERN 1.4 / MAP 1.1 | 200/200 | 100.0% |

### Non-conformités (10 premières)

- `TR-02` seq 33 (DEC-00033) : explication absente ou trop courte
- `TR-04` seq 60 (DEC-00060) : confiance faible (0.31) sans revue humaine
- `TR-02` seq 77 (DEC-00077) : explication absente ou trop courte
- `TR-03` seq 120 (DEC-00120) : décision défavorable à haut risque sans revue humaine
- `TR-05` seq 125 (DEC-00125) : sources de données non déclarées

## 3. Anomalies détectées

| ID | Entrée (seq) | Type | Gravité | Détail |
|---|---|---|---|---|
| ANO-001 | 60 | outlier_confidence | moyenne | confidence=0.31 (médiane 0.82) |
| ANO-002 | 90 | outlier_latency_ms | moyenne | latency_ms=950.0 ms (médiane 119.20) |
| ANO-003 | 126 | derive_taux_refus | haute | taux de refus 67% vs référence 29%, p=5.3e-04 (fenêtre seq 126-155) |
| ANO-004 | 156 | derive_taux_refus | haute | taux de refus 67% vs référence 29%, p=5.3e-04 (fenêtre seq 156-185) |

### Description et recommandation par type

| Type | Description | Recommandation |
|---|---|---|
| outlier_confidence | Score de confiance très éloigné du comportement habituel. | Examiner les décisions à confiance atypique et vérifier la qualité des données d'entrée. |
| outlier_latency_ms | Temps de réponse très éloigné du comportement habituel (alerte de performance). | Analyser la charge et les dépendances au moment des pics de latence ; ajouter une alerte de supervision. |
| derive_taux_refus | Hausse statistiquement significative du taux de refus. | Geler le déploiement de la version suspecte, comparer les distributions d'entrée et revenir à la version précédente si la dérive est confirmée. |

Synthèse : outlier_confidence x1, outlier_latency_ms x1, derive_taux_refus x2

## 4. Inspection de décisions (span_id)

| decision_id | span_id | Violations | Anomalies | Hash recalculé |
|---|---|---|---|---|
| DEC-00120 | `0072b86c32368f99` | TR-03 | - | OK |
| DEC-00060 | `c5cea8a5411876d2` | TR-04 | outlier_confidence | OK |
| DEC-00126 | `94dbaab68ed656f2` | - | derive_taux_refus | OK |

## 5. Recommandations correctives

| ID | Priorité | Déclencheur | Action | Responsable | Délai | Décisions | Références |
|---|---|---|---|---|---|---|---|
| REC-01 | P1 Haute | derive_taux_refus | Geler le déploiement de la version suspecte, comparer les distributions d'entrée et revenir à la version précédente si la dérive est confirmée. | Équipe ML + MLOps | 3 j | 2 | NIST MEASURE 2.5 · MANAGE 4.1 |
| REC-02 | P1 Haute | TR-04 | Router vers une revue humaine toute décision sous le seuil de confiance ; recalibrer le modèle si le cas se répète. | Équipe ML | 7 j | 1 | AI Act Art. 15 · NIST MEASURE 2.5 |
| REC-03 | P1 Haute | TR-03 | Bloquer l'envoi de tout refus à haut risque sans revue humaine enregistrée, et réexaminer rétroactivement les décisions listées. | Responsable conformité + métier | 3 j | 1 | AI Act Art. 14 · NIST GOVERN 3.2 |
| REC-04 | P2 Moyenne | TR-02 | Rendre l'explication obligatoire (raisons principales du score, ex. SHAP) avant toute notification à la personne concernée. | Équipe ML | 14 j | 2 | AI Act Art. 13 · NIST MEASURE 2.9 |
| REC-05 | P2 Moyenne | TR-05 | Documenter les sources de données de chaque décision (registre de données / lignage). | Data governance | 14 j | 1 | AI Act Art. 10 · NIST MAP 2.3 |
| REC-06 | P2 Moyenne | outlier_confidence | Examiner les décisions à confiance atypique et vérifier la qualité des données d'entrée. | Équipe ML | 14 j | 1 | AI Act Art. 15 · NIST MEASURE 2.5 |
| REC-07 | P3 Faible | outlier_latency_ms | Analyser la charge et les dépendances au moment des pics de latence ; ajouter une alerte de supervision. | Équipe infra/MLOps | 30 j | 1 | NIST MANAGE 4.1 |

### Décisions nécessitant une intervention humaine

4 élément(s) à examiner (30 premiers ci-dessous).

| N° | Priorité | Décision | Entrée | Motifs |
|---|---|---|---|---|
| 1 | P1 | DEC-00060 | 60 | TR-04 : confiance faible ou invalide sans revue humaine |
| 2 | P1 | DEC-00120 | 120 | TR-03 : décision défavorable à haut risque sans revue humaine |
| 3 | P1 | DEC-00126 | 126 | derive_taux_refus : taux de refus 67% vs référence 29%, p=5.3e-04 (fenêtre seq 126-155) |
| 4 | P1 | DEC-00156 | 156 | derive_taux_refus : taux de refus 67% vs référence 29%, p=5.3e-04 (fenêtre seq 156-185) |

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
