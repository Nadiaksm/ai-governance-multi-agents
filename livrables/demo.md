---
title: "Scénario de démonstration en direct (8 à 10 minutes)"
lang: fr
---

Préparation : `python -m streamlit run app.py`, scénario « Incident complet », graine 42, 200 décisions. Garder un audit déjà lancé en secours. Avec un LLM, cocher le mode rapide (environ 20 secondes) ; le mode complet prend environ 4 minutes sur CPU.

| Étape | Action | À montrer et à dire |
|---|---|---|
| 1 (1 min) | Lancer l'audit, ouvrir le Tableau de bord | 200 décisions, 195 conformes, 5 non-conformités, 4 anomalies |
| 2 (1 min) | Agents | 4 agents, 6 missions, enquête et correctifs conditionnels, messages échangés |
| 3 (2 min) | Traçabilité : rechercher DEC-00120 | Décision, span, hash, règle TR-03 violée |
| 4 (1 min) | Démonstration de falsification : modification | Maillon rompu ; puis suppression_fin : seule l'ancre la révèle |
| 5 (1 min) | Anomalies | Pic de latence, dérive du taux de refus avec p-valeur |
| 6 (2 min) | Supervision humaine : traiter DEC-00120 | Auteur et commentaire obligatoires ; l'intervention survit au redémarrage |
| 7 (1 min) | OpenTelemetry puis Rapports | Chronologie des spans ; télécharger le PDF |
| 8 (1 min) | Scénario « Fonctionnement nominal » | Enquête et correctifs ignorés, aucune fausse alerte |

# Questions probables

- **Que se passe-t-il si un attaquant réécrit tout ?** Le chaînage local ne le détecte pas : il faut une ancre signée ou externe.
- **Le LLM peut-il falsifier un constat ?** Non : les constats viennent d'outils déterministes ; seul le texte vient du LLM, et il doit être relu.
- **Est-ce une certification AI Act ?** Non, une aide à l'audit.
