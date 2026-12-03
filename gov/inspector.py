"""Inspecteur de décision : retrouve une décision par decision_id ou span_id et reconstitue son dossier d'audit."""
import json
import os

from gov.compliance import build_rules
from gov.journal import compute_hash


def _spans(state):
    if getattr(state, "_span_index", None) is None:
        idx = {}
        p = os.path.join(state.out_dir, "traces.jsonl")
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                if line.strip():
                    s = json.loads(line)
                    idx[s["span_id"]] = s
        state._span_index = idx
    return state._span_index


def find_entry(state, ident):
    for pos, e in enumerate(state.entries):
        if e["decision"].get("decision_id") == ident or e.get("span_id") == ident or e.get("trace_id") == ident:
            return pos, e
    return None, None


def inspect(state, ident):
    pos, e = find_entry(state, str(ident).strip())
    if e is None:
        return {"found": False, "identifiant": ident}
    d = e["decision"]
    span = _spans(state).get(e.get("span_id"))
    prev_ok = pos == 0 or state.entries[pos - 1]["hash"] == e["prev_hash"]
    rules = []
    for r in build_rules(state.config.get("conf_min", 0.55)):
        ok, msg = r.check(d)
        rules.append({"rule": r.id, "titre": r.title, "ai_act": r.ai_act, "nist": r.nist, "ok": ok, "detail": msg})
    return {
        "found": True,
        "decision_id": d.get("decision_id"),
        "span_id": e.get("span_id"),
        "trace_id": e.get("trace_id"),
        "position": pos,
        "decision": d,
        "span": ({"nom": span["name"], "duree_ms": round((span["end_ns"] - span["start_ns"]) / 1e6, 3),
                  "attributs": span["attributes"]} if span else None),
        "integrite": {"hash_recalcule_ok": compute_hash(e["prev_hash"], e) == e["hash"], "chainage_ok": prev_ok},
        "regles": rules,
        "violations": [r["rule"] for r in rules if not r["ok"]],
        "anomalies": [{"type": a.kind, "severite": a.severity, "detail": a.detail} for a in state.anomalies if a.seq == e["seq"]],
    }


def compact(res):
    """Version courte renvoyée au LLM."""
    if not res.get("found"):
        return res
    return {"decision_id": res["decision_id"], "span_id": res["span_id"], "violations": res["violations"],
            "anomalies": res["anomalies"], "integrite": res["integrite"],
            "resultat": res["decision"].get("outcome"), "confiance": res["decision"].get("confidence"),
            "revue_humaine": res["decision"].get("human_review")}
