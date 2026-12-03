"""Outils (fonctions déterministes et vérifiables) mis à disposition des agents LLM."""
import os
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from gov import inspector, remediation, review, summary_check
from gov.anomaly import DetecteurAnomalies
from gov.compliance import VerificateurConformite
from gov.docs import RedacteurDocumentation, default_summary
from gov.journal import Journaliseur, read_journal, verify_with_anchor
from gov.schemas import (AnomalyData, AnomalyResult, CasesResult, ChainResult, ComplianceResult, Finding,
                         InspectionResult, JournalResult, Recommendation, RecommendationResult, ReportResult,
                         validate_decisions)
from gov.tamper import apply_tamper


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    fn: Callable
    output: type = None  # schéma Pydantic du résultat

    def schema(self):
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": {"type": "object", "properties": self.properties, "required": []}}}


def prioritaires(state, k=5):
    order = {"TR-03": 0, "TR-04": 1, "TR-02": 2, "TR-05": 3, "TR-06": 4, "TR-01": 5}
    sev = {"critique": 0, "haute": 1, "moyenne": 3}
    cases = {}

    position = {}
    for i, e in enumerate(state.entries):
        position.setdefault(e["seq"], i)

    def add(pos, score, reason):
        if not 0 <= pos < len(state.entries):
            return
        e = state.entries[pos]
        c = cases.setdefault(e["decision"].get("decision_id"), {"score": 9, "raisons": [], "span_id": e.get("span_id")})
        c["score"] = min(c["score"], score)
        c["raisons"].append(reason)

    if not state.chain.get("ok", True) and state.entries and state.chain.get("bad_seq") is not None:
        # entrée fautive, ou la dernière qui la précède si elle a disparu du journal
        bad = state.chain["bad_seq"]
        pos = position.get(bad, max((i for i, e in enumerate(state.entries) if e["seq"] < bad), default=0))
        add(pos, -1, state.chain.get("reason", "intégrité"))
    for f in (state.comp or {}).get("findings", []):
        add(position.get(f["seq"], -1), order.get(f["rule"], 5), f"{f['rule']}: {f['detail']}")
    for a in state.anomalies:
        add(position.get(a.seq, -1), sev.get(a.severity, 3), f"{a.kind}: {a.detail}")
    ranked = sorted(cases.items(), key=lambda kv: (kv[1]["score"], -len(kv[1]["raisons"])))
    return [{"decision_id": did, "span_id": c["span_id"], "raisons": c["raisons"][:3]} for did, c in ranked[:k]]


def build_tools(state) -> dict:
    cfg = state.config
    jpath = os.path.join(state.out_dir, "journal.jsonl")

    def journaliser_decisions():
        state.schema_issues = validate_decisions(state.decisions)
        jr = Journaliseur(state.tracer, jpath)
        for d in state.decisions:
            jr.log(d)
        jr.seal()
        state.logged = True
        if state.tamper:  # simulation d'un acteur malveillant APRES l'écriture (visible dans les traces)
            with state.tracer.start_as_current_span("attack.simulated") as sp:
                sp.set_attribute("attack.kind", state.tamper)
                apply_tamper(jpath, state.tamper)
            state.notes.append(f"Attaque simulée sur le journal : {state.tamper}")
        state.entries = read_journal(jpath)
        return {"decisions_journalisees": len(state.decisions), "dernier_hash": jr.prev[:16],
                "ecarts_schema": len(state.schema_issues)}

    def verifier_chaine():
        state.chain = verify_with_anchor(jpath)
        state.entries = read_journal(jpath)
        state.verified = True
        return {"integrite_ok": state.chain["ok"], "raison": state.chain["reason"], "entrees": len(state.entries)}

    def verifier_conformite():
        comp = VerificateurConformite(state.tracer, cfg["conf_min"]).check_all(state.entries)
        for f in comp["findings"]:
            Finding.model_validate(f)
        state.comp = comp
        fails = Counter(f["rule"] for f in state.comp["findings"])
        return {"decisions": len(state.entries), "non_conformites": len(state.comp["findings"]),
                "par_regle": dict(fails), "exemples": state.comp["findings"][:3]}

    def detecter_anomalies():
        found = DetecteurAnomalies(
            state.tracer, cfg["z_thr"], cfg["window"], cfg["drift_thr"]).detect(
            [e["decision"] for e in state.entries], state.chain.get("ok", True),
            state.chain.get("bad_seq"), state.chain.get("reason"), seqs=[e["seq"] for e in state.entries])
        for a in found:
            AnomalyData.model_validate(a.__dict__)
        state.anomalies = found
        state.detected = True
        return {"anomalies": len(state.anomalies), "par_type": dict(Counter(a.kind for a in state.anomalies)),
                "par_severite": dict(Counter(a.severity for a in state.anomalies))}

    def lister_cas_prioritaires(max_cas=5):
        return {"cas": prioritaires(state, int(max_cas or 5))}

    def inspecter_decision(identifiant=""):
        res = inspector.inspect(state, identifiant)
        if res.get("found"):
            if not any(i["decision_id"] == res["decision_id"] for i in state.inspections):
                state.inspections.append(res)
            state.investigated = True
        return inspector.compact(res)

    def generer_recommandations():
        recos = remediation.build(state)
        for r in recos:
            Recommendation.model_validate(r)
        state.recos = recos
        state.remediated = True
        return {"nb": len(state.recos), "par_priorite": dict(Counter(r["priorite"] for r in state.recos)),
                "top": [f"{r['priorite']} {r['declencheur']}: {r['action'][:70]}" for r in state.recos[:4]]}

    def rediger_rapport(resume_executif=""):
        state.review = review.build(state)
        summary = (resume_executif or "").strip()
        if summary:
            state.summary_problems = summary_check.check(summary, state)
            if state.summary_problems:
                state.notes.append("Résumé du LLM écarté (remplacé par le résumé déterministe) : " + " ; ".join(state.summary_problems))
                summary = ""
        state.summary = summary or default_summary(state)
        state.report_path = RedacteurDocumentation(state.tracer).write(state.out_dir, state)
        return {"rapport": os.path.basename(state.report_path)}

    T = Tool
    return {
        "journaliseur": [
            T("journaliser_decisions", "Écrit toutes les décisions dans le journal chaîné par hachage (SHA-256) et crée un span OpenTelemetry par décision.", {}, journaliser_decisions, JournalResult),
            T("verifier_chaine", "Vérifie l'intégrité de la chaîne de hachage et de l'ancre (rupture, modification, troncature).", {}, verifier_chaine, ChainResult)],
        "verificateur": [
            T("verifier_conformite", "Applique les règles AI Act / NIST AI RMF à chaque décision journalisée.", {}, verifier_conformite, ComplianceResult),
            T("generer_recommandations", "Génère les recommandations correctives priorisées (P0 à P3) avec responsable, délai et référence réglementaire.", {}, generer_recommandations, RecommendationResult)],
        "detecteur": [
            T("detecter_anomalies", "Détecte valeurs aberrantes, dérives, données manquantes, incohérentes ou sensibles, doublons et incohérences d'horodatage.", {}, detecter_anomalies, AnomalyResult),
            T("lister_cas_prioritaires", "Liste les décisions les plus problématiques (avec decision_id et span_id).",
              {"max_cas": {"type": "integer", "description": "Nombre de cas (défaut 5)"}}, lister_cas_prioritaires, CasesResult),
            T("inspecter_decision", "Inspecte une décision à partir de son decision_id ou de son span_id : règles, intégrité, anomalies, span OpenTelemetry.",
              {"identifiant": {"type": "string", "description": "decision_id ou span_id"}}, inspecter_decision, InspectionResult)],
        "redacteur": [
            T("rediger_rapport", "Écrit le rapport d'audit final. Le paramètre resume_executif est un résumé de 4 à 6 phrases rédigé par l'agent.",
              {"resume_executif": {"type": "string", "description": "Résumé exécutif en français"}}, rediger_rapport, ReportResult)],
    }
