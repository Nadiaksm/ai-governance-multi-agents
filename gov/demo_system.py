"""Système agentique simulé (scoring de crédit, usage à haut risque - AI Act Annexe III)."""
import hashlib
import random
from datetime import datetime, timedelta, timezone

ALL_INJECT = ("drift", "explain", "confidence", "latency", "oversight", "sources")


def generate_decisions(n=200, seed=42, inject=None):
    inject = set(ALL_INJECT if inject is None and n > 150 else (inject or ()))
    rnd = random.Random(seed)
    t0 = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    ds, de = int(n * 0.7), min(int(n * 0.7) + 40, n)
    out = []
    for i in range(n):
        drift = "drift" in inject and ds <= i < de
        refus = rnd.random() < (0.75 if drift else 0.25)
        conf = min(1, max(0, rnd.gauss(0.82, 0.05)))
        lat = max(20, rnd.gauss(120, 12))
        out.append({
            "decision_id": f"DEC-{i:05d}",
            "timestamp": (t0 + timedelta(minutes=i)).isoformat(),
            "agent": "agent_scoring_credit",
            "model_version": "credit-scoring-v2.4.0-rc" if drift else "credit-scoring-v2.3.1",
            "inputs_hash": hashlib.sha256(f"client-{rnd.random()}".encode()).hexdigest()[:32],
            "data_sources": ["bureau_credit", "historique_interne"],
            "risk_level": "high",
            "outcome": "refus" if refus else "accord",
            "confidence": round(conf, 3),
            "latency_ms": round(lat, 1),
            "explanation": "Score basé sur ratio d'endettement, ancienneté bancaire et incidents de paiement.",
            "human_review": "done" if refus else "none",
        })

    def at(i):
        return i if i < n else None

    if "explain" in inject:
        for i, v in ((33, ""), (77, "n/a")):
            if at(i) is not None:
                out[i]["explanation"] = v
    if "confidence" in inject and at(60) is not None:
        out[60].update(confidence=0.31, human_review="none")
    if "latency" in inject and at(90) is not None:
        out[90]["latency_ms"] = 950.0
    if "latency_many" in inject:
        for i in (30, 90, 150):
            if at(i) is not None:
                out[i]["latency_ms"] = 900.0 + i
    if "oversight" in inject and at(120) is not None:
        out[120].update(outcome="refus", human_review="none")
    if "oversight_many" in inject:
        refus_idx = [i for i, d in enumerate(out) if d["outcome"] == "refus"]
        for i in refus_idx[::6]:
            out[i]["human_review"] = "none"
    if "sources" in inject and at(125) is not None:
        out[125]["data_sources"] = []
    if "duplicates" in inject:
        for i in (40, 100):
            if at(i) is not None:
                out[i]["decision_id"] = out[i - 1]["decision_id"]
    if "timestamps" in inject:
        for i in (45, 110):
            if at(i) is not None:
                out[i]["timestamp"] = (t0 - timedelta(days=1)).isoformat()
    return out
