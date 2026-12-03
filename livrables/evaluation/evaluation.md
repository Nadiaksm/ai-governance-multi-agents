# Résultats de l'évaluation expérimentale

30 graines, 200 décisions par exécution, 3 défauts de chaque classe par exécution. Données synthétiques : ces chiffres mesurent le comportement du système sur des défauts connus, pas sa performance sur des données réelles.

## Détection des défauts injectés

| Défaut injecté | Détecteur | VP | FP | FN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|
| Champ obligatoire absent | TR-01 | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Justification absente | TR-02 | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Refus à haut risque sans revue | TR-03 | 111 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Confiance faible sans revue | TR-04 | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Sources absentes | TR-05 | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Risque non classifié | TR-06 | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Latence excessive | outlier_latency_ms | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Confiance atypique | outlier_confidence | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Identifiant dupliqué | id_duplique | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Horodatage incohérent | horodatage_incoherent | 90 | 0 | 0 | 1.0 | 1.0 | 1.0 |

## Dérive : faux positifs et rappel

| Décisions | Exécutions saines | Fausses alertes | Taux de faux positifs | Rappel (dérive de 40 décisions) |
|---|---|---|---|---|
| 50 | 100 | 1 | 0.01 | n/a |
| 200 | 100 | 1 | 0.01 | 0.833 |
| 1000 | 100 | 1 | 0.01 | 0.9 |

## Intégrité du journal

| Attaque | Essais | Alertes | Taux |
|---|---|---|---|
| aucune | 30 | 0 | 0.0 |
| modification | 30 | 30 | 1.0 |
| suppression_fin | 30 | 30 | 1.0 |
| suppression_milieu | 30 | 30 | 1.0 |

## Comparaison avec Isolation Forest (valeurs aberrantes)

| Méthode | VP | FP | FN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|
| Z-score robuste (retenu) | 270 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Isolation Forest (contamination auto) | 270 | 410 | 0 | 0.397 | 1.0 | 0.568 |
| Isolation Forest (contamination connue) | 253 | 17 | 17 | 0.937 | 0.937 | 0.937 |

## Couverture, complétude et fiabilité

| Mesure | Résultat |
|---|---|
| Décisions reliées à un span | 6000/6000 |
| Étapes d'agent tracées | 180/180 |
| Règles de conformité exercées | 6/6 |
| Rapports fidèles (chiffres et recommandations) | 30/30 |

## Temps moyen par agent (mode règles)

| Agent | Mission | Moyenne (ms) | Max (ms) |
|---|---|---|---|
| Journaliseur | Journalisation | 22.11 | 24.4 |
| Vérificateur-Conformité | Contrôle de conformité | 0.7 | 0.9 |
| Détecteur-Anomalies | Détection d'anomalies | 3.39 | 6.4 |
| Détecteur-Anomalies | Enquête sur les cas graves | 1.71 | 2.7 |
| Vérificateur-Conformité | Recommandations correctives | 0.56 | 1.2 |
| Rédacteur-Documentation | Rapport d'audit | 0.78 | 1.7 |

## Surcoût de la journalisation et de l'observabilité

| Configuration | µs par décision | Facteur |
|---|---|---|
| Écriture simple | 12.1 | 1.0 |
| Journal chaîné | 33.3 | 2.75 |
| Journal chaîné + OpenTelemetry | 87.9 | 7.27 |

## Graphiques

![Détection](detection.png)

![Temps](temps_agents.png)

![Surcoût](surcout.png)
