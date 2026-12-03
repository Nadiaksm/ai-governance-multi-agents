"""File des décisions nécessitant une intervention humaine (règles déterministes)."""
from gov.remediation import INTEGRITY, missing_ids

PRIORITIES = ("P0", "P1")
RULE_REASONS = {"TR-03": "décision défavorable à haut risque sans revue humaine",
                "TR-04": "confiance faible ou invalide sans revue humaine"}


def build(state) -> list:
    """Une ligne par décision : {item, seq, decision_id, priorite, motifs}."""
    by_seq = {e["seq"]: e["decision"].get("decision_id") for e in state.entries}
    cases = {}

    def add(seq, did, prio, reason):
        c = cases.setdefault((seq, str(did)), {"seq": seq, "decision_id": did, "priorite": prio, "motifs": []})
        c["priorite"] = min(c["priorite"], prio)
        if reason not in c["motifs"]:
            c["motifs"].append(reason)

    for a in state.anomalies:
        if a.severity not in ("critique", "haute"):
            continue
        prio = "P0" if a.severity == "critique" else "P1"
        gone = missing_ids(state) if a.kind in INTEGRITY else []
        for did in gone:
            add(a.seq, did, prio, f"{a.kind} : décision absente ou illisible dans le journal")
        if not gone:
            add(a.seq, by_seq.get(a.seq), prio, f"{a.kind} : {a.detail}")
    for f in (state.comp or {}).get("findings", []):
        if f["rule"] in RULE_REASONS:
            add(f["seq"], f["decision_id"], "P1", f"{f['rule']} : {RULE_REASONS[f['rule']]}")
    ranked = sorted(cases.values(), key=lambda c: (c["priorite"], c["seq"]))
    return [{"item": i, **c} for i, c in enumerate(ranked, 1)]
