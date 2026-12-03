---
title: "Gouvernance et traçabilité des décisions algorithmiques"
subtitle: "Système multi-agents — Projet IA Agentique"
author: "Auteur(s) : à compléter"
date: "Décembre 2026"
lang: fr
---

# Problème

- Des algorithmes décident sur des personnes (ex. crédit : haut risque)
- Il faut savoir quoi, avec quelles données, sous quel contrôle humain
- Et prouver que les traces n'ont pas été modifiées

# Principes

- Les preuves sont produites par du code déterministe
- Un contrôle non exécuté n'est jamais « 0 problème »
- L'humain décide, et son intervention est tracée

# Quatre agents

| Agent | Mission |
|---|---|
| Journaliseur | Journal chaîné et vérification |
| Vérificateur-Conformité | 6 règles, puis recommandations |
| Détecteur-Anomalies | Détection, puis enquête |
| Rédacteur-Documentation | Rapport d'audit |

# Orchestration LangGraph

- Un nœud orchestrateur, un nœud par mission
- Enquête et recommandations seulement s'il y a un problème
- Outils limités à la mission en cours
- Garde-fous ; mode règles sans LLM
- Point d'interruption pour la validation humaine

# Traçabilité

- SHA-256 chaîné : numéro, horodatage, trace, span, décision
- Ancre contre la troncature
- OpenTelemetry : décisions, agents, outils, messages
- Registre chaîné des audits et des interventions

# Conformité (aide à l'audit)

- TR-01 à TR-06 : AI Act art. 9, 10, 12 à 15
- NIST AI RMF : GOVERN, MAP, MEASURE, MANAGE
- Ce n'est pas une certification juridique

# Anomalies

- Valeurs aberrantes (z-score robuste)
- Dérive : écart minimal et test exact de Fisher
- Données manquantes, incohérentes ou sensibles
- Doublons, horodatages, intégrité

# Démonstration

1. Audit d'un incident complet
2. Dossier d'une décision
3. Falsification : le maillon rompu
4. Intervention humaine
5. Rapport PDF

# Résultats

- Défauts ponctuels injectés : précision et rappel 1,00 (données synthétiques)
- Dérive : fausses alertes de 4–11 % à 1 % ; rappel 0,83–0,90
- Intégrité : toutes les attaques testées détectées
- Surcoût : 12 µs vers 88 µs par décision

# LLM : ce que l'essai montre

- `qwen2.5:3b` local : outils bien appelés
- Environ 4 minutes par audit complet, 20 secondes en mode rapide
- Mais des phrases parfois fausses
- D'où la règle : le LLM ne produit jamais les preuves

# Limites et suite

- Données synthétiques, pas d'étude d'équité
- Ancre locale : signer ou externaliser
- Auteur non authentifié
- Suite : signature, rôles, Jaeger, Docker
