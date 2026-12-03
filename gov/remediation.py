"""Recommandations correctives automatiques : priorisées, avec responsable, délai et référence."""
from collections import Counter

PRIO = {0: ("P0", "Critique"), 1: ("P1", "Haute"), 2: ("P2", "Moyenne"), 3: ("P3", "Faible")}

# clé -> (priorité, action, responsable, délai en jours, références)
ACTIONS = {
    "TR-01": (2, "Valider le schéma des décisions en entrée du pipeline et refuser tout enregistrement sans les champs obligatoires.",
              "Équipe data/ML", 14, "AI Act Art. 12 · NIST MEASURE 2.8"),
    "TR-02": (2, "Rendre l'explication obligatoire (raisons principales du score, ex. SHAP) avant toute notification à la personne concernée.",
              "Équipe ML", 14, "AI Act Art. 13 · NIST MEASURE 2.9"),
    "TR-03": (1, "Bloquer l'envoi de tout refus à haut risque sans revue humaine enregistrée, et réexaminer rétroactivement les décisions listées.",
              "Responsable conformité + métier", 3, "AI Act Art. 14 · NIST GOVERN 3.2"),
    "TR-04": (1, "Router vers une revue humaine toute décision sous le seuil de confiance ; recalibrer le modèle si le cas se répète.",
              "Équipe ML", 7, "AI Act Art. 15 · NIST MEASURE 2.5"),
    "TR-05": (2, "Documenter les sources de données de chaque décision (registre de données / lignage).",
              "Data governance", 14, "AI Act Art. 10 · NIST MAP 2.3"),
    "TR-06": (2, "Classifier le niveau de risque du système (Annexe III) et l'enregistrer dans chaque décision.",
              "Responsable conformité", 14, "AI Act Art. 9 · NIST GOVERN 1.4"),
    "integrite_journal": (0, "Isoler le journal, restaurer depuis une sauvegarde signée, ouvrir une enquête de sécurité et notifier le RSSI/DPO.",
                          "RSSI + DPO", 1, "AI Act Art. 12 · NIST MANAGE 4.1"),
    "troncature_journal": (0, "Restaurer les entrées manquantes depuis la sauvegarde, identifier l'accès en écriture et stocker l'ancre hors du journal.",
                           "RSSI + équipe infra", 1, "AI Act Art. 12 · NIST MANAGE 4.1"),
    "derive_taux_refus": (1, "Geler le déploiement de la version suspecte, comparer les distributions d'entrée et revenir à la version précédente si la dérive est confirmée.",
                          "Équipe ML + MLOps", 3, "NIST MEASURE 2.5 · MANAGE 4.1"),
    "derive_taux_accord": (1, "Vérifier les critères d'acceptation et la version du modèle ; réexaminer les accords de la période et revenir à la version précédente si la dérive est confirmée.",
                           "Équipe ML + risque crédit", 3, "NIST MEASURE 2.5 · MANAGE 4.1"),
    "outlier_confidence": (2, "Examiner les décisions à confiance atypique et vérifier la qualité des données d'entrée.",
                           "Équipe ML", 14, "AI Act Art. 15 · NIST MEASURE 2.5"),
    "outlier_latency_ms": (3, "Analyser la charge et les dépendances au moment des pics de latence ; ajouter une alerte de supervision.",
                           "Équipe infra/MLOps", 30, "NIST MANAGE 4.1"),
    "donnee_manquante": (2, "Compléter la donnée à la source et rejeter en entrée les enregistrements qui ne la portent pas.",
                         "Équipe data", 14, "AI Act Art. 10 · NIST MAP 2.3"),
    "donnee_incoherente": (2, "Contrôler les types et les bornes à la source ; corriger le producteur de la donnée.",
                           "Équipe data", 7, "AI Act Art. 15 · NIST MEASURE 2.5"),
    "agent_inhabituel": (2, "Vérifier que cet agent est déclaré et autorisé à décider ; sinon bloquer ses écritures.",
                         "RSSI + équipe ML", 3, "AI Act Art. 12 · NIST GOVERN 1.4"),
    "donnee_sensible": (2, "Retirer la donnée personnelle du texte libre à la source et restreindre l'accès au journal concerné.",
                        "DPO + équipe data", 7, "RGPD art. 5 (minimisation) · AI Act Art. 10"),
    "id_duplique": (2, "Garantir l'unicité des identifiants de décision (contrainte en base ou clé idempotente).",
                    "Équipe data", 14, "AI Act Art. 12"),
    "horodatage_incoherent": (3, "Synchroniser les horloges (NTP) et horodater côté serveur.",
                              "Équipe infra", 30, "AI Act Art. 12"),
}


INTEGRITY = {"integrite_journal", "troncature_journal"}


def _id_at(entries, seq):
    return next((e["decision"].get("decision_id") for e in entries if e["seq"] == seq), None)


def missing_ids(state) -> list:
    """Décisions reçues par le Journaliseur mais absentes (ou illisibles) dans le journal relu."""
    gone = Counter(d.get("decision_id") for d in state.decisions)
    gone -= Counter(e["decision"].get("decision_id") for e in state.entries)
    return list(gone)


def build(state) -> list:
    groups = {}
    if state.comp:
        for f in state.comp["findings"]:
            groups.setdefault(f["rule"], []).append(f["decision_id"])
    for a in state.anomalies:
        # suppression ou troncature : les décisions touchées sont celles qui manquent ; sinon, l'entrée signalée
        ids = (missing_ids(state) if a.kind in INTEGRITY else None) or [_id_at(state.entries, a.seq)]
        groups.setdefault(a.kind, []).extend(ids)
    recos = []
    for key, ids in groups.items():
        if key not in ACTIONS:
            continue
        p, action, owner, days, refs = ACTIONS[key]
        ids = [i for i in ids if i]
        uniq = list(dict.fromkeys(ids))
        recos.append({
            "priorite": PRIO[p][0], "niveau": PRIO[p][1], "_p": p, "declencheur": key,
            "action": action, "proprietaire": owner, "delai_jours": days, "references": refs,
            "nb_decisions": len(uniq), "exemples": uniq[:8],
        })
    recos.sort(key=lambda r: (r["_p"], -r["nb_decisions"]))
    for i, r in enumerate(recos, 1):
        r["id"] = f"REC-{i:02d}"
        r.pop("_p")
    return recos
