"""Contrôle déterministe du résumé rédigé par un LLM : en cas de contradiction, il est écarté.

Contrôle volontairement limité (nombres inconnus et contradictions les plus graves) : un résumé accepté
doit tout de même être relu."""
import re
from collections import Counter

# identifiants et références qui contiennent des chiffres sans être des résultats
REFERENCES = re.compile(r"\b(?:TR-\d+|P[0-3]|DEC-\d+|IMP-\d+|REC-\d+|ANO-\d+|SHA-256|(?:Art\.?|article)\s*\d+(?:\s*(?:à|et|,)\s*\d+)*|"
                        r"2024/1689|AI RMF 1\.0|(?:GOVERN|MAP|MEASURE|MANAGE)\s*\d+(?:\.\d+)?)", re.I)
NEGATION = r"(?<!pas )(?<!pas été )(?<!aucune )(?<!non )"


def _known_numbers(st) -> set:
    values = {len(st.entries), len(st.decisions), len(st.anomalies), len(st.recos), len(st.review),
              len(st.errors), len(st.blocked), len(st.inspections), 0, 1}
    values.update(Counter(a.kind for a in st.anomalies).values())
    values.update(Counter(a.severity for a in st.anomalies).values())
    values.update(Counter(r["priorite"] for r in st.recos).values())
    values.add(sum(r["priorite"] in ("P0", "P1") for r in st.recos))
    if st.comp:
        findings = st.comp["findings"]
        values.update({len(findings), len({f["rule"] for f in findings}), len({f["seq"] for f in findings})})
        values.update(Counter(f["rule"] for f in findings).values())
    values.update(int(x) for x in re.findall(r"\d+", str(st.chain.get("reason", ""))))  # numéros d'entrée de la rupture
    return values


def check(summary: str, st) -> list:
    """Liste des problèmes (vide si le résumé est acceptable)."""
    text = summary.lower()
    problems = []
    known = _known_numbers(st)
    unknown = sorted({int(x) for x in re.findall(r"(?<![\w.,])\d+(?![\w%]|[.,]\d)", REFERENCES.sub(" ", summary))} - known)
    if unknown:
        problems.append(f"nombres absents des résultats : {', '.join(map(str, unknown[:5]))}")
    broken = r"(compromis|falsifi|altér|corromp|rompu|rupture|tronqu)"
    if st.verified and not st.chain.get("ok") and not re.search(broken, text):
        problems.append("l'atteinte à l'intégrité du journal n'est pas mentionnée")
    if st.verified and st.chain.get("ok") and re.search(r"(journal|chaîne)[^.]{0,40}\b(est|a été)\s+" + broken, text):
        problems.append("le journal est présenté à tort comme compromis")
    if (not st.verified or not st.chain.get("ok")) and re.search(r"(journal|chaîne)[^.]{0,30}\b(est|reste)\s+(intègre|valide)", text):
        problems.append("le journal est présenté à tort comme intègre")
    if (st.comp is None or st.comp["findings"]) and re.search(r"aucune non[- ]conformité", text):
        problems.append("absence de non-conformité annoncée à tort")
    if (not st.detected or st.anomalies) and re.search(r"aucune anomalie", text):
        problems.append("absence d'anomalie annoncée à tort")
    if st.errors and not re.search(r"(incomplet|échec|erreur)", text):
        problems.append("le caractère incomplet de l'audit n'est pas mentionné")
    return problems
