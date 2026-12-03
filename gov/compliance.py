"""Vérificateur-Conformité : règles liées à l'AI Act (UE 2024/1689) et au NIST AI RMF 1.0.
Mapping indicatif (aide à l'audit, pas un avis juridique)."""
from dataclasses import dataclass
from typing import Callable

REQUIRED = ["decision_id", "timestamp", "agent", "model_version", "inputs_hash", "outcome"]


@dataclass
class Rule:
    id: str
    title: str
    ai_act: str
    nist: str
    check: Callable[[dict], tuple]


def r_fields(d):
    missing = [k for k in REQUIRED if not d.get(k)]
    return (not missing, f"champs manquants: {missing}" if missing else "ok")


def r_explain(d):
    ok = len(str(d.get("explanation", "")).strip()) >= 20
    return ok, "ok" if ok else "explication absente ou trop courte"


def r_oversight(d):
    if d.get("risk_level") == "high" and d.get("outcome") == "refus":
        ok = d.get("human_review") == "done"
        return ok, "ok" if ok else "décision défavorable à haut risque sans revue humaine"
    return True, "ok"


def r_data(d):
    ok = bool(d.get("data_sources"))
    return ok, "ok" if ok else "sources de données non déclarées"


def r_risk(d):
    ok = d.get("risk_level") in {"minimal", "limited", "high"}
    return ok, "ok" if ok else "niveau de risque non classifié"


def build_rules(conf_min: float = 0.55):
    def r_confidence(d):
        c = d.get("confidence")
        if not isinstance(c, (int, float)) or isinstance(c, bool) or not 0 <= c <= 1:
            return False, "confiance invalide ou absente"
        if c < conf_min and d.get("human_review") != "done":
            return False, f"confiance faible ({c:.2f}) sans revue humaine"
        return True, "ok"

    return [
        Rule("TR-01", "Journalisation : champs obligatoires", "Art. 12", "MEASURE 2.8 / MANAGE 4.1", r_fields),
        Rule("TR-02", "Transparence : explication de la décision", "Art. 13", "MEASURE 2.9", r_explain),
        Rule("TR-03", "Contrôle humain des décisions à haut risque", "Art. 14", "GOVERN 3.2", r_oversight),
        Rule("TR-04", f"Exactitude / robustesse : confiance (seuil {conf_min})", "Art. 15", "MEASURE 2.5", r_confidence),
        Rule("TR-05", "Gouvernance des données : sources déclarées", "Art. 10", "MAP 2.3 / MEASURE 2.10", r_data),
        Rule("TR-06", "Gestion des risques : classification", "Art. 9", "GOVERN 1.4 / MAP 1.1", r_risk),
    ]


RULES = build_rules()


class VerificateurConformite:
    name = "verificateur_conformite"

    def __init__(self, tracer, conf_min: float = 0.55):
        self.tracer = tracer
        self.rules = build_rules(conf_min)

    def check_all(self, entries: list) -> dict:
        with self.tracer.start_as_current_span("engine.verificateur_conformite") as span:
            findings, stats = [], {r.id: {"pass": 0, "fail": 0} for r in self.rules}
            for e in entries:
                d = e["decision"]
                for r in self.rules:
                    ok, msg = r.check(d)
                    stats[r.id]["pass" if ok else "fail"] += 1
                    if not ok:
                        findings.append({"rule": r.id, "decision_id": d.get("decision_id"), "seq": e["seq"], "detail": msg})
            span.set_attribute("compliance.decisions", len(entries))
            span.set_attribute("compliance.violations", len(findings))
            return {"findings": findings, "stats": stats, "rules": self.rules}
