---
title: "Agent de gouvernance et de traçabilité des décisions algorithmiques multi-agents"
subtitle: "Projet d'examen — IA Agentique (Master, S3)"
author: "Auteur(s) : à compléter"
date: "Décembre 2026"
lang: fr
toc-title: "Sommaire"
---

# Résumé

Les systèmes algorithmiques qui prennent des décisions sur des personnes doivent pouvoir être audités : savoir ce qui a été décidé, avec quelles données, sous quel contrôle humain, et prouver que ces traces n'ont pas été modifiées. Ce projet réalise un système de quatre agents, orchestrés par un graphe LangGraph, qui journalise des décisions dans une chaîne SHA-256, les confronte à six règles inspirées de l'AI Act et du NIST AI RMF, détecte des anomalies, propose des corrections, organise une supervision humaine tracée et rédige un rapport. Les contrôles sont déterministes ; un modèle de langage local, facultatif, choisit des outils et rédige du texte. Sur des défauts injectés dans des données synthétiques, les règles et les détecteurs ponctuels atteignent un rappel et une précision de 1 ; la détection de dérive, statistique, présente 1 % de fausses alertes pour un rappel de 0,83 à 0,90.

# Contexte et problématique

Le cas d'étude est un système de **notation de crédit**, usage classé à haut risque par l'AI Act (annexe III, point 5 b). Le règlement (UE) 2024/1689 exige notamment une journalisation (art. 12), une transparence envers le déployeur (art. 13), un contrôle humain (art. 14) et des garanties de robustesse (art. 15). Le NIST AI RMF 1.0 organise la gestion du risque en quatre fonctions : GOVERN, MAP, MEASURE, MANAGE.

La question traitée : **comment un système multi-agents peut-il rendre des décisions algorithmiques traçables et auditables, sans que ses propres agents deviennent une source d'erreur non contrôlée ?**

Trois principes en découlent :

1. les preuves (empreintes, constats, anomalies) sont produites par du code déterministe, jamais par un modèle de langage ;
2. un contrôle non exécuté n'est jamais présenté comme « aucun problème » ;
3. l'humain reste le décideur, et ses interventions sont elles-mêmes tracées.

# Architecture

## Les quatre agents

| Agent | Rôle | Outils | Missions |
|---|---|---|---|
| Journaliseur | Greffier du journal | journaliser_decisions, verifier_chaine | Journalisation |
| Vérificateur-Conformité | Contrôleur AI Act / NIST | verifier_conformite, generer_recommandations | Contrôle ; recommandations |
| Détecteur-Anomalies | Analyste | detecter_anomalies, lister_cas_prioritaires, inspecter_decision | Détection ; enquête |
| Rédacteur-Documentation | Auteur du rapport | rediger_rapport | Rapport |

Chaque agent a un rôle, un objectif, des instructions, des outils et un contexte explicites. Les **missions** sont les étapes confiées aux agents. Pendant une mission, seuls ses outils sont autorisés (moindre privilège) : tout autre appel est bloqué, journalisé et signalé.

## Orchestration

```
START -> orchestrateur -> journalisation  -> orchestrateur
                       -> conformite      -> orchestrateur
                       -> anomalies       -> orchestrateur
                       -> enquete         -> orchestrateur   (si problèmes)
                       -> recommandations -> orchestrateur   (si problèmes)
                       -> rapport         -> orchestrateur
         orchestrateur -> finalisation -> [validation_humaine] -> END
```

Le graphe LangGraph comporte un nœud orchestrateur et un nœud par mission, reliés par des arêtes conditionnelles. Les dépendances sont imposées par une fonction déterministe : les recommandations ne peuvent pas précéder la détection ; sans journal, aucun contrôle n'est lancé. Quand deux missions sont possibles, le LLM peut choisir l'ordre. L'état du graphe conserve les missions faites, les erreurs, les étapes et la file de revue ; un point d'interruption permet d'attendre une validation humaine.

## Communication et validation

Les échanges (tâche, résultat, transmission) sont des messages validés par Pydantic, tracés et affichés. Les résultats d'outils sont validés par des schémas. Les décisions auditées sont, elles, **jamais corrigées ni rejetées** : un écart de schéma est un constat.

## Boucle d'un agent

Avec un LLM, l'agent reçoit sa mission et ses outils, les appelle, puis conclut. Un **garde-fou** vérifie ensuite que l'état attendu est atteint ; sinon il exécute lui-même les outils obligatoires. Sans LLM, le « mode règles » appelle les mêmes outils. En cas d'échec, l'erreur est enregistrée et l'audit se poursuit en mode dégradé, marqué « AUDIT INCOMPLET ».

# Traçabilité et intégrité

## Journal chaîné

Chaque entrée contient un numéro, l'heure d'enregistrement, la décision, les identifiants de trace et le hash précédent :

```
h(i) = SHA-256( h(i-1) || canonique(seq, recorded_at, trace_id, span_id, decision) )
```

Une **ancre** (nombre d'entrées et dernier hash) révèle la troncature. Une ancre absente ou une ligne illisible invalide le journal. Un journal existant n'est jamais écrasé.

## Observabilité

Chaque décision, agent, outil, message et choix de routage produit un span OpenTelemetry exporté en JSONL ; les entrées du journal portent le trace_id et le span_id correspondants.

## Persistance

Chaque audit a son dossier ; décisions, résultats et file de revue sont stockés dans SQLite. Un **registre chaîné** global contient l'empreinte de chaque audit et chaque intervention humaine. Une modification de la base, du journal ou du registre est signalée, et l'écriture est refusée si le registre n'est plus fiable.

## Limites cryptographiques

Le chaînage ne protège pas contre un attaquant capable de réécrire à la fois les fichiers, l'ancre et le registre. En production, il faudrait signer l'ancre avec une clé détenue ailleurs ou la déposer dans un stockage externe en écriture unique, avec horodatage tiers.

# Conformité et anomalies

## Règles

| Règle | Vérification | Références (indicatives) |
|---|---|---|
| TR-01 | Champs obligatoires présents | Art. 12 ; MEASURE 2.8 |
| TR-02 | Explication d'au moins 20 caractères | Art. 13 ; MEASURE 2.9 |
| TR-03 | Refus à haut risque avec revue humaine | Art. 14 ; GOVERN 3.2 |
| TR-04 | Confiance valide, revue sous le seuil | Art. 15 ; MEASURE 2.5 |
| TR-05 | Sources de données déclarées | Art. 10 ; MAP 2.3 |
| TR-06 | Niveau de risque classifié | Art. 9 ; GOVERN 1.4 |

La matrice détaillée figure dans `livrables/matrice_conformite.md`. Ce mapping est une aide à l'audit, **pas une certification juridique**. TR-02 ne juge pas la qualité d'une explication, et TR-05 ne juge pas la qualité des données.

## Détection d'anomalies

- **Valeurs aberrantes** (confiance, latence) : z-score robuste *z = 0,6745 × (x − médiane) / MAD*, seuil 4,5.
- **Dérive** des taux de refus et d'accord : fenêtres de 30 décisions comparées à une période de référence ; alerte si l'écart dépasse 0,25 **et** si le test exact de Fisher unilatéral donne *p ≤ 0,02 / (2m)* pour *m* fenêtres (correction de Bonferroni).
- **Données** manquantes ou incohérentes, agent très minoritaire, donnée personnelle dans le texte libre.
- **Séquence** : identifiants dupliqués, horodatages incohérents.
- **Intégrité** : altération ou troncature du journal.

Chaque anomalie porte un identifiant, une description, une gravité et une recommandation. Les comportements des agents de gouvernance (outil bloqué, échec, boucle, résumé écarté) sont signalés séparément.

# Supervision humaine

La file contient les problèmes d'intégrité, les anomalies critiques ou hautes, les refus à haut risque sans revue et les confiances faibles sans revue. L'humain valide, rejette ou demande une investigation, avec auteur et commentaire obligatoires. Une intervention ne modifie jamais une entrée existante : elle s'ajoute à la chaîne.

![Supervision humaine](images/supervision.png){width=85%}

# Interface

L'interface Streamlit propose huit pages : tableau de bord, agents, traçabilité, conformité, anomalies, OpenTelemetry, supervision humaine et rapports (PDF, Markdown, ZIP). Elle permet de démontrer une falsification sur une copie du journal et d'identifier le maillon rompu.

![Tableau de bord](images/tableau_de_bord.png){width=85%}

![Anomalies et seuils](images/anomalies.png){width=85%}

![Chronologie des spans](images/opentelemetry.png){width=85%}

# Sécurité et protection des données

Outils limités à la mission en cours ; masquage dans l'interface des courriels, téléphones, IBAN, numéros de carte et de sécurité sociale (détection par motifs, non exhaustive) ; le champ d'explication n'est pas transmis au LLM ; le LLM tourne en local, sans clé d'API. Le dossier de données conserve les décisions brutes et doit être protégé par des droits d'accès.

# Évaluation expérimentale

## Protocole

30 graines, 200 décisions synthétiques par exécution, trois défauts de chaque classe injectés à des positions aléatoires. Le script `scripts/evaluation.py` reproduit les mesures.

## Détection

| Défaut injecté | Détecteur | Précision | Rappel | F1 |
|---|---|---|---|---|
| Champ obligatoire absent | TR-01 | 1,00 | 1,00 | 1,00 |
| Justification absente | TR-02 | 1,00 | 1,00 | 1,00 |
| Refus à haut risque sans revue | TR-03 | 1,00 | 1,00 | 1,00 |
| Confiance faible sans revue | TR-04 | 1,00 | 1,00 | 1,00 |
| Sources absentes | TR-05 | 1,00 | 1,00 | 1,00 |
| Risque non classifié | TR-06 | 1,00 | 1,00 | 1,00 |
| Latence excessive | valeur aberrante | 1,00 | 1,00 | 1,00 |
| Confiance atypique | valeur aberrante | 1,00 | 1,00 | 1,00 |
| Identifiant dupliqué | doublon | 1,00 | 1,00 | 1,00 |
| Horodatage incohérent | séquence | 1,00 | 1,00 | 1,00 |

**Interprétation.** Ces scores parfaits ne mesurent pas une performance sur données réelles : les défauts sont nets et les détecteurs sont des règles écrites pour eux. Ils vérifient l'absence d'oubli et d'interférence.

## Dérive : l'arbitrage

| Décisions | Faux positifs avant | Faux positifs après | Rappel avant | Rappel après |
|---|---|---|---|---|
| 50 | 4 % | 1 % | — | — |
| 200 | 6 % | 1 % | 0,97 | 0,83 |
| 1000 | 11 % | 1 % | 1,00 | 0,90 |

« Avant » désigne le seuil fixe de 0,25, « après » le seuil complété par le test de Fisher (100 exécutions saines par taille). La dérive simulée dure 40 décisions. La réduction des fausses alertes se paie par des dérives courtes manquées.

## Intégrité

Sur 30 essais, les modifications, suppressions au milieu et troncatures sont toutes détectées, sans alerte sur les journaux intacts.

## Comparaison avec Isolation Forest

| Méthode | Précision | Rappel | F1 |
|---|---|---|---|
| Z-score robuste | 1,00 | 1,00 | 1,00 |
| Isolation Forest, contamination « auto » | 0,40 | 1,00 | 0,57 |
| Isolation Forest, contamination connue | 0,94 | 0,94 | 0,94 |

Sur deux variables et des écarts nets, la méthode simple suffit et reste explicable. Isolation Forest pourrait être préférable pour des anomalies multivariées, non testées ici.

## Complétude et performances

Les 6000 décisions sont reliées à un span, les 180 étapes d'agents sont tracées, les 6 règles sont exercées et les 30 rapports concordent avec les résultats.

![Temps moyen par mission](../evaluation/temps_agents.png){width=75%}

![Coût d'enregistrement d'une décision](../evaluation/surcout.png){width=75%}

Sur la machine d'essai, enregistrer une décision coûte environ 12 µs en écriture simple, 33 µs avec chaînage et 88 µs avec chaînage et traces. Le facteur 7 reste négligeable devant la latence d'une décision (environ 120 ms ici).

## Essai avec un modèle de langage réel

Avec Ollama et `qwen2.5:3b` sur CPU, les six missions s'exécutent avec appels d'outils et sans erreur, en 3 min 30 à 4 min 30 par audit (deux scénarios essayés). Un garde-fou a complété l'enquête. Le texte du modèle contient parfois des erreurs, par exemple une rupture de chaîne rattachée à la règle TR-03 ou une priorité P0 présentée comme P1. Le contrôle automatique du résumé (nombres inconnus, contradictions majeures) ne les détecte pas toutes. En mode rapide (modèle réservé au résumé final), le même audit prend environ 20 secondes. Cela confirme le choix de ne confier au modèle aucune preuve.

# Tests

La suite automatisée couvre les onze scénarios attendus (décision normale, justification absente, source absente, doublon, latence, décision critique sans supervision, journal modifié, dérive, erreur d'agent, outil non autorisé, fidélité du rapport), l'intégrité, la persistance, la supervision, l'orchestration et l'affichage des pages. Le résultat figure dans `livrables/resultats_tests.txt`.

# Limites et perspectives

- Données entièrement synthétiques ; aucune évaluation sur un système réel.
- Aucune évaluation des biais ni de l'équité des décisions.
- Intégrité locale sans signature ni stockage externe.
- Auteur d'une intervention déclaré, non authentifié ; pas de gestion des rôles.
- Supervision réalisée après l'audit dans l'interface ; l'interruption du graphe n'est exploitée que par le code et les tests.
- Dérive mesurée sur les seuls taux de décision, avec une référence prise au début du lot.
- Masquage par motifs incomplet.

Perspectives : signature de l'ancre, authentification, suivi de la distribution des entrées, évaluation de l'équité, export des traces vers Jaeger et conteneurisation.

# Conclusion

Le système répond à la problématique en séparant strictement la preuve, produite par du code vérifiable, de l'assistance, confiée à des agents encadrés. La traçabilité relie chaque décision à son entrée chaînée et à sa trace ; les échecs sont visibles ; l'humain intervient et son intervention est conservée. Les résultats expérimentaux valident le fonctionnement sur des cas contrôlés, pas la conformité juridique d'un système réel.

# Références

- Règlement (UE) 2024/1689 du Parlement européen et du Conseil (AI Act).
- NIST, *Artificial Intelligence Risk Management Framework (AI RMF 1.0)*, NIST AI 100-1, 2023.
- NIST, FIPS 180-4, *Secure Hash Standard*.
- Documentation OpenTelemetry, LangGraph, Pydantic, Streamlit, Ollama.
- B. Iglewicz, D. Hoaglin, *How to Detect and Handle Outliers*, 1993 (z-score modifié).
- F. T. Liu, K. M. Ting, Z.-H. Zhou, *Isolation Forest*, ICDM, 2008.
