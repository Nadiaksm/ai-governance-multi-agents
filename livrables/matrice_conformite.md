---
title: "Matrice de conformité"
subtitle: "Agent de gouvernance et de traçabilité des décisions algorithmiques"
lang: fr
---

> Correspondance **indicative**, destinée à l'aide à l'audit. Ce n'est ni un avis juridique ni une certification. Les numéros d'articles et de sous-catégories NIST sont à vérifier dans les textes officiels (règlement (UE) 2024/1689 ; NIST AI RMF 1.0).

# Applicabilité selon la classification du système

| Classification | Portée des exigences des articles 9 à 15 | Comportement de l'outil |
|---|---|---|
| Haut risque (ex. évaluation de solvabilité, annexe III point 5 b) | Obligatoires pour le système | Toutes les règles s'appliquent |
| Risque limité | Non obligatoires ; obligations de transparence propres (art. 50) | Les règles restent appliquées comme bonnes pratiques |
| Risque minimal | Non obligatoires | Idem |
| Non classifié | La classification doit d'abord être établie | TR-06 signale la décision |

Limite : l'outil applique TR-01, TR-02, TR-04 et TR-05 à toutes les décisions ; seul TR-03 dépend du niveau « high » (et d'un résultat « refus »). Le calendrier d'application des obligations « haut risque » a fait l'objet d'une proposition de report : à vérifier avant toute conclusion.

# Règles automatisées

| Règle | Objectif | AI Act | NIST AI RMF | Mécanisme de vérification | Preuves | Applicabilité |
|---|---|---|---|---|---|---|
| TR-01 | Journaliser les champs nécessaires | Art. 12 | MEASURE 2.8, MANAGE 4.1 | Présence de decision_id, timestamp, agent, model_version, inputs_hash, outcome | journal.jsonl, constats | Toutes |
| TR-02 | Rendre la décision explicable | Art. 13 (transparence envers le déployeur ; voir aussi art. 86) | MEASURE 2.9 | Explication d'au moins 20 caractères (la qualité n'est pas évaluée) | journal.jsonl, constats | Toutes |
| TR-03 | Contrôle humain des décisions défavorables | Art. 14 | GOVERN 3.2 | high + refus impose human_review = done | constats, file de revue, registre | Haut risque, refus |
| TR-04 | Fiabilité du score | Art. 15 | MEASURE 2.5 | Confiance dans [0, 1] ; sous le seuil, revue obligatoire | constats, file de revue | Toutes |
| TR-05 | Gouvernance des données | Art. 10 | MAP 2.3, MEASURE 2.10 | data_sources non vide (le contenu n'est pas audité) | constats | Toutes |
| TR-06 | Gestion des risques | Art. 9 | GOVERN 1.4, MAP 1.1 | risk_level parmi minimal, limited, high | constats | Toutes |

# Mécanismes transversaux

| Mécanisme | Objectif | AI Act | NIST AI RMF | Vérification | Preuves |
|---|---|---|---|---|---|
| Journal chaîné SHA-256 et ancre | Traçabilité et intégrité | Art. 12 | MANAGE 4.1 | Recalcul de la chaîne, comparaison à l'ancre | journal.jsonl, journal.anchor.json |
| Traces OpenTelemetry | Observabilité de chaque étape | Art. 12 | MEASURE 2.8 | trace_id et span_id reliés au journal | traces.jsonl |
| Rapport d'audit | Documentation | Art. 11 (contribution partielle) | GOVERN 1.4 | Tests de fidélité aux résultats | rapport_gouvernance.md / .pdf |
| File de revue et registre | Supervision humaine tracée | Art. 14 | GOVERN 3.2 | Vérification du registre chaîné | registre.jsonl, base SQLite |
| Détection d'anomalies et de dérive | Surveillance après déploiement | Art. 15, art. 72 | MEASURE 2.5, MANAGE 4.1 | Évaluation sur défauts injectés | anomalies, livrables/evaluation |
| Masquage et alerte de données personnelles | Minimisation | Art. 10 (et RGPD art. 5) | MAP 2.3 | Motifs : courriel, téléphone, IBAN, carte, n° de sécurité sociale | anomalies donnee_sensible |

# Non couvert

Système de gestion des risques complet (art. 9), documentation technique complète (annexe IV), évaluation des biais et de la représentativité des données (art. 10), cybersécurité du modèle (art. 15), enregistrement et évaluation de conformité du fournisseur.
