"""Reports Center : rapport structuré en onze sections, construit uniquement à partir d'un audit enregistré.

Il complète le rapport rédigé par l'agent (rapport_gouvernance.md, inchangé) ; JSON, Markdown et PDF
sont produits à partir de la même structure."""
import json
from collections import Counter

from gov import privacy
from gov.docs import table
from gov.pdf import markdown_to_pdf
from gov.store import ACTIONS, PENDING


def _tbl(headers, rows, empty):
    return {"colonnes": headers, "lignes": rows} if rows else empty


def build(a) -> dict:
    """a : vue d'audit (ui.data.Audit)."""
    outcomes = Counter(str(e["decision"].get("outcome")) for e in a.entries)
    risks = Counter(str(e["decision"].get("risk_level")) for e in a.entries)
    stamps = [str(e["decision"].get("timestamp")) for e in a.entries if e["decision"].get("timestamp")]
    models = sorted({str(e["decision"].get("model_version", "?")) for e in a.entries})
    rules = []
    if a.comp:
        for r in a.comp["rules"]:
            s = a.comp["stats"][r.id]
            total = s["pass"] + s["fail"]
            rules.append([r.id, r.title, r.ai_act, r.nist, s["fail"], f"{s['pass'] / total:.1%}" if total else "n/a"])
    kinds = Counter((x.kind, x.severity) for x in a.anomalies)
    m = a.metrics()
    summary = a.agent_summary() or "Résumé de l'agent indisponible."
    sections = {
        "Executive Summary": [summary] + (["AUDIT INCOMPLET : au moins un agent a échoué."] if a.meta["errors"] else []),
        "Audit Scope": {"Audit": a.run_id, "Date (UTC)": a.created_at[:19].replace("T", " "), "Source": a.source_label,
                        "Période des décisions": f"{min(stamps)} -> {max(stamps)}" if stamps else "inconnue",
                        "Modèle(s) audité(s)": ", ".join(models) or "inconnu"},
        "Decision Statistics": {"Décisions journalisées": len(a.entries),
                                "Résultats": ", ".join(f"{k} : {v}" for k, v in outcomes.items()),
                                "Niveaux de risque": ", ".join(f"{k} : {v}" for k, v in risks.items())},
        "Compliance Findings": _tbl(["Règle", "Intitulé", "AI Act", "NIST AI RMF", "Violations", "Taux"], rules,
                                    "Contrôle de conformité non exécuté."),
        "Risk Assessment": {"Anomalies critiques": "non recherchées" if not a.detected else m["critical"],
                            "Éléments soumis à un humain": len(a.queue),
                            "Priorité P0": sum(q["priorite"] == "P0" for q in a.queue),
                            "Priorité P1": sum(q["priorite"] == "P1" for q in a.queue)},
        "Anomaly Analysis": _tbl(["Type", "Gravité", "Nombre"], [[k, s, c] for (k, s), c in sorted(kinds.items())],
                                 "Aucune anomalie détectée." if a.detected else "Détection non exécutée."),
        "Journal Integrity": {"À la fin de l'audit": {True: "valide", False: "compromis", None: "non vérifié"}[a.chain_ok],
                              "Motif": a.chain_reason or "-",
                              "Vérification actuelle de l'audit": a.check["reason"],
                              "Dernier hash": a.entries[-1]["hash"] if a.entries else "-"},
        "OpenTelemetry Metrics": {"Spans": len(a.spans), "Spans en erreur": sum(s["status"] == "ERROR" for s in a.spans),
                                  "Appels d'outils": sum(s["name"].startswith("tool.") for s in a.spans),
                                  "Couverture des traces": "-" if m["coverage"] is None else f"{m['coverage']:.1%}",
                                  "Durée moyenne par étape d'agent": "-" if m["latency"] is None else f"{m['latency']:.1f} ms"},
        "Human Oversight": _tbl(["Date", "Auteur", "Décision", "Action", "Commentaire"],
                                [[i["date"], i["auteur"], i["decision_id"], ACTIONS[i["action"]], i["commentaire"]]
                                 for i in a.interventions], "Aucune intervention enregistrée."),
        "Recommendations": _tbl(["Priorité", "Déclencheur", "Action", "Responsable", "Délai (j)"],
                                [[r["priorite"], r["declencheur"], r["action"], r["proprietaire"], r["delai_jours"]]
                                 for r in a.recos],
                                "Non déterminées : audit incomplet." if a.meta["errors"] else "Aucune action requise."),
        "Limitations": ["Correspondance AI Act / NIST AI RMF indicative : ce n'est pas une certification juridique.",
                        "L'ancre du journal est locale : un attaquant réécrivant journal, ancre et registre n'est pas détecté.",
                        "Le masquage des données personnelles procède par motifs et n'est pas exhaustif.",
                        "Les résumés rédigés par un LLM doivent être relus."],
    }
    pending = sum(q["statut"] == PENDING for q in a.queue)
    sections["Human Oversight"] = {"Éléments restant à examiner": pending, "interventions": sections["Human Oversight"]}
    return privacy.mask_obj({"titre": "GovernAI : rapport d'audit", "audit": a.run_id, "sections": sections})


def _render(value) -> list:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [f"- {v}" for v in value]
    if set(value) == {"colonnes", "lignes"}:
        return table(value["colonnes"], value["lignes"])
    out = []
    for k, v in value.items():
        if isinstance(v, dict):
            out += ["", *_render(v)]
        else:
            out.append(f"- **{k}** : {v}")
    return out


def to_markdown(report: dict) -> str:
    lines = [f"# {report['titre']}", "", f"Audit `{report['audit']}`", ""]
    for number, (title, value) in enumerate(report["sections"].items(), 1):
        lines += [f"## {number}. {title}", "", *_render(value), ""]
    return "\n".join(lines) + "\n"


def to_json(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2, default=str)


def to_pdf(report: dict) -> bytes:
    return markdown_to_pdf(to_markdown(report))
