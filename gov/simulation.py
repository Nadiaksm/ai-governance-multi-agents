"""Audit Simulation Lab : décisions SIMULÉES avec incidents injectés à un taux choisi (reproductible par la graine).

La vérité terrain (quelle entrée porte quel incident) est conservée pour la comparer aux constats de l'audit."""
import random
from datetime import datetime, timedelta

from gov.demo_system import generate_decisions

# clé -> (libellé, constat attendu : identifiant de règle ou type d'anomalie)
INCIDENTS = {
    "explication": ("Missing Explanation", "TR-02"),
    "doublon": ("Duplicate Decisions", "id_duplique"),
    "latence": ("Abnormal Latency", "outlier_latency_ms"),
    "supervision": ("High-Risk Decision Without Human Review", "TR-03"),
    "derive": ("Decision Drift", "derive_taux_refus"),
}


def simulate(n: int, seed: int, rate: float, kinds: list):
    """Retourne (décisions, injections) où injections = {incident: [positions]}.

    `rate` est la part des décisions touchée, répartie entre les incidents ponctuels ; la dérive, qui n'a de sens
    que sur une période, occupe un bloc contigu en fin de flux."""
    unknown = set(kinds) - set(INCIDENTS)
    if unknown:
        raise ValueError(f"incident inconnu : {', '.join(sorted(unknown))}")
    decisions = generate_decisions(n, seed, inject=())
    rnd = random.Random(seed + 1)
    injected = {}
    if "derive" in kinds:
        start, length = int(n * 0.65), min(60, n - int(n * 0.65))
        for i in range(start, start + length):
            refus = rnd.random() < 0.8
            decisions[i].update(outcome="refus" if refus else "accord", model_version="credit-scoring-v2.4.0-rc",
                                human_review="done" if refus else "none")
        injected["derive"] = list(range(start, start + length))
    point = [k for k in kinds if k != "derive"]
    if not point or rate <= 0:
        return decisions, injected
    per_kind = max(1, round(n * rate / len(point)))
    free = list(range(1, n))
    rnd.shuffle(free)
    for kind in point:
        chosen, free = sorted(free[:per_kind]), free[per_kind:]
        for i in chosen:
            d = decisions[i]
            if kind == "explication":
                d["explanation"] = ""
            elif kind == "doublon":
                d["decision_id"] = decisions[i - 1]["decision_id"]
            elif kind == "latence":
                d["latency_ms"] = round(rnd.uniform(900, 1200), 1)
            elif kind == "supervision":
                d.update(outcome="refus", human_review="none")
        injected[kind] = chosen
    # un horodatage légèrement perturbé n'est pas injecté : les dates restent croissantes
    for i in range(1, n):
        if decisions[i]["timestamp"] < decisions[i - 1]["timestamp"]:
            decisions[i]["timestamp"] = (datetime.fromisoformat(decisions[i - 1]["timestamp"])
                                         + timedelta(minutes=1)).isoformat()
    return decisions, injected


def ground_truth(injected: dict, findings: list, anomalies: list) -> list:
    """Pour chaque incident injecté : nombre injecté et nombre retrouvé par l'audit."""
    rows = []
    for kind, positions in injected.items():
        label, expected = INCIDENTS[kind]
        if expected.startswith("TR-"):
            found = {f["seq"] for f in findings if f["rule"] == expected}
        else:
            found = {a.seq for a in anomalies if a.kind == expected}
        if kind == "derive":  # une dérive est signalée par fenêtre, pas décision par décision
            rows.append({"incident": label, "constat": expected, "injectes": 1, "detectes": int(bool(found))})
        else:
            rows.append({"incident": label, "constat": expected, "injectes": len(positions),
                         "detectes": len(found & set(positions))})
    return rows
