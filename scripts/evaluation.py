"""Évaluation expérimentale reproductible : python scripts/evaluation.py [--seeds 30]

Écrit les tableaux (CSV, Markdown) et les graphiques dans livrables/evaluation/.
Les mesures de détection sont déterministes à graine fixée ; les temps dépendent de la machine."""
import argparse
import csv
import json
import os
import random
import re
import statistics as stats
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from opentelemetry import trace  # noqa: E402
from sklearn.ensemble import IsolationForest  # noqa: E402

from gov.anomaly import DetecteurAnomalies  # noqa: E402
from gov.demo_system import generate_decisions  # noqa: E402
from gov.journal import Journaliseur, canonical, verify_with_anchor  # noqa: E402
from gov.tamper import KINDS, apply_tamper  # noqa: E402
from gov.telemetry import init_tracing  # noqa: E402
from main import run  # noqa: E402

NOOP = trace.NoOpTracer()

# classe de défaut -> (étiquette attendue, modification appliquée à une décision)
POINT_DEFECTS = {
    "Champ obligatoire absent": ("TR-01", lambda d, prev: d.pop("model_version")),
    "Justification absente": ("TR-02", lambda d, prev: d.update(explanation="")),
    "Refus à haut risque sans revue": ("TR-03", lambda d, prev: d.update(outcome="refus", human_review="none")),
    "Confiance faible sans revue": ("TR-04", lambda d, prev: d.update(confidence=0.5, human_review="none")),
    "Sources absentes": ("TR-05", lambda d, prev: d.update(data_sources=[])),
    "Risque non classifié": ("TR-06", lambda d, prev: d.update(risk_level="?")),
    "Latence excessive": ("outlier_latency_ms", lambda d, prev: d.update(latency_ms=900.0)),
    "Confiance atypique": ("outlier_confidence", lambda d, prev: d.update(confidence=0.3, human_review="done")),
    "Identifiant dupliqué": ("id_duplique", lambda d, prev: d.update(decision_id=prev["decision_id"])),
    "Horodatage incohérent": ("horodatage_incoherent", lambda d, prev: d.update(timestamp="2020-01-01T00:00:00+00:00")),
}


def annotated(seed, n=200, per_class=3):
    """Données saines + défauts injectés à des positions tirées au hasard. Retourne (décisions, vérité terrain)."""
    rnd = random.Random(seed)
    decs = generate_decisions(n, seed, inject=())
    positions = rnd.sample(range(5, n - 5, 3), per_class * len(POINT_DEFECTS))  # espacées pour rester indépendantes
    truth = {}
    for k, (label, change) in enumerate(POINT_DEFECTS.values()):
        for pos in positions[k * per_class:(k + 1) * per_class]:
            change(decs[pos], decs[pos - 1])
            truth.setdefault(label, set()).add(pos)
            # retirer la revue d'un refus à haut risque crée aussi un vrai TR-03
            if label == "TR-04" and decs[pos]["outcome"] == "refus":
                truth.setdefault("TR-03", set()).add(pos)
    return decs, truth


def detections(r):
    found = {}
    for f in r["comp"]["findings"]:
        found.setdefault(f["rule"], set()).add(f["seq"])
    for a in r["anomaly_list"]:
        found.setdefault(a.kind, set()).add(a.seq)
    return found


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def eval_injections(seeds, tmp):
    counts = {name: [0, 0, 0] for name in POINT_DEFECTS}
    runs = []
    for seed in seeds:
        decs, truth = annotated(seed)
        r = run(decisions=decs, out=os.path.join(tmp, f"inj{seed}"))
        found = detections(r)
        for name, (label, _) in POINT_DEFECTS.items():
            expected, got = truth.get(label, set()), found.get(label, set())
            # un défaut injecté d'une autre classe peut légitimement déclencher la même règle
            side = {"TR-04": truth.get("outlier_confidence", set()), "outlier_confidence": truth.get("TR-04", set())}.get(label, set())
            c = counts[name]
            c[0] += len(expected & got)
            c[1] += len(got - expected - side)
            c[2] += len(expected - got)
        runs.append(r)
    rows = []
    for name, (tp, fp, fn) in counts.items():
        p, rec, f1 = prf(tp, fp, fn)
        rows.append({"Défaut injecté": name, "Détecteur": POINT_DEFECTS[name][0], "VP": tp, "FP": fp, "FN": fn,
                     "Précision": round(p, 3), "Rappel": round(rec, 3), "F1": round(f1, 3)})
    return rows, runs


def drift_alerts(decs):
    return [a for a in DetecteurAnomalies(NOOP).detect(decs) if a.kind.startswith("derive")]


def eval_drift(seeds, false_seeds):
    rows = []
    for n in (50, 200, 1000):
        flagged = sum(bool(drift_alerts(generate_decisions(n, s, inject=()))) for s in range(false_seeds))
        detected = None
        if n >= 200:
            detected = sum(any(a.kind == "derive_taux_refus" and a.seq + 30 > int(n * 0.7)
                               for a in drift_alerts(generate_decisions(n, s, inject=("drift",)))) for s in seeds) / len(seeds)
        rows.append({"Décisions": n, "Exécutions saines": false_seeds, "Fausses alertes": flagged,
                     "Taux de faux positifs": round(flagged / false_seeds, 3),
                     "Rappel (dérive de 40 décisions)": "n/a" if detected is None else round(detected, 3)})
    return rows


def eval_integrity(seeds, tmp):
    rows = []
    for kind in ["aucune", *KINDS]:
        detected = 0
        for seed in seeds:
            path = os.path.join(tmp, f"int-{kind}-{seed}", "journal.jsonl")
            jr = Journaliseur(NOOP, path)
            for d in generate_decisions(100, seed, inject=()):
                jr.log(d)
            jr.seal()
            if kind != "aucune":
                apply_tamper(path, kind)
            detected += not verify_with_anchor(path)["ok"]
        rows.append({"Attaque": kind, "Essais": len(seeds), "Alertes": detected, "Taux": round(detected / len(seeds), 3)})
    return rows


def eval_isolation_forest(seeds):
    """Valeurs aberrantes (latence, confiance) : z-score robuste contre Isolation Forest."""
    z, forest, informed = [0, 0, 0], [0, 0, 0], [0, 0, 0]
    for seed in seeds:
        decs, truth = annotated(seed)
        expected = truth["outlier_latency_ms"] | truth["outlier_confidence"] | truth["TR-04"]
        got = {a.seq for a in DetecteurAnomalies(NOOP).detect(decs) if a.kind.startswith("outlier")}
        X = [[d.get("confidence") or 0, d.get("latency_ms") or 0] for d in decs]
        iso, known = ({i for i, v in enumerate(IsolationForest(random_state=seed, contamination=c).fit_predict(X)) if v == -1}
                      for c in ("auto", len(expected) / len(decs)))
        for c, g in ((z, got), (forest, iso), (informed, known)):
            c[0] += len(expected & g)
            c[1] += len(g - expected)
            c[2] += len(expected - g)
    rows = []
    for name, (tp, fp, fn) in (("Z-score robuste (retenu)", z), ("Isolation Forest (contamination auto)", forest),
                               ("Isolation Forest (contamination connue)", informed)):
        p, r, f1 = prf(tp, fp, fn)
        rows.append({"Méthode": name, "VP": tp, "FP": fp, "FN": fn, "Précision": round(p, 3), "Rappel": round(r, 3), "F1": round(f1, 3)})
    return rows


def eval_completeness(runs):
    entries = linked = steps = traced = reports = faithful = 0
    rules = set()
    for r in runs:
        spans = [json.loads(l) for l in open(os.path.join(r["out"], "traces.jsonl"), encoding="utf-8")]
        ids = {s["span_id"] for s in spans}
        entries += len(r["entries"])
        linked += sum(e["span_id"] in ids for e in r["entries"])
        steps += len(r["steps"])
        traced += min(len(r["steps"]), sum(s["name"].startswith("agent.") and s["name"] != "agent.message" for s in spans))
        rules |= {f["rule"] for f in r["comp"]["findings"]}
        text = open(r["report"], encoding="utf-8").read()
        reports += 1
        faithful += (re.search(r"Non-conformités : \*\*(\d+)\*\*", text).group(1) == str(r["violations"])
                     and re.search(r"Anomalies : \*\*(\d+)\*\*", text).group(1) == str(r["anomalies"])
                     and all(x["id"] in text for x in r["recos"]))
    return [{"Mesure": "Décisions reliées à un span", "Résultat": f"{linked}/{entries}"},
            {"Mesure": "Étapes d'agent tracées", "Résultat": f"{traced}/{steps}"},
            {"Mesure": "Règles de conformité exercées", "Résultat": f"{len(rules)}/6"},
            {"Mesure": "Rapports fidèles (chiffres et recommandations)", "Résultat": f"{faithful}/{reports}"}]


def eval_timing(runs):
    per_mission = {}
    for r in runs:
        for s in r["steps"]:
            per_mission.setdefault((s["titre"], s["mission_titre"]), []).append(s["duree_ms"])
    return [{"Agent": a, "Mission": m, "Moyenne (ms)": round(stats.mean(v), 2), "Max (ms)": round(max(v), 2)}
            for (a, m), v in per_mission.items()]


def eval_overhead(tmp, n=2000, repeats=5):
    decs = generate_decisions(n, 1, inject=())

    def plain(i):
        path = os.path.join(tmp, f"plain{i}.jsonl")
        for d in decs:
            with open(path, "a", encoding="utf-8") as f:
                f.write(canonical(d) + "\n")

    def chained(i):
        jr = Journaliseur(NOOP, os.path.join(tmp, f"chain{i}", "journal.jsonl"))
        for d in decs:
            jr.log(d)

    def traced(i):
        out = os.path.join(tmp, f"traced{i}")
        provider = init_tracing(out)
        jr = Journaliseur(provider.get_tracer("eval"), os.path.join(out, "journal.jsonl"))
        for d in decs:
            jr.log(d)
        provider.shutdown()

    rows, base = [], None
    for name, fn in (("Écriture simple", plain), ("Journal chaîné", chained), ("Journal chaîné + OpenTelemetry", traced)):
        times = []
        for i in range(repeats):
            t0 = time.perf_counter()
            fn(i)
            times.append((time.perf_counter() - t0) * 1e6 / n)
        us = stats.median(times)
        base = base or us
        rows.append({"Configuration": name, "µs par décision": round(us, 1), "Facteur": round(us / base, 2)})
    return rows


def md_table(rows):
    head = list(rows[0])
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(str(r[h]) for h in head) + " |" for r in rows])


def barh(path, labels, series, title, xlabel):
    fig, ax = plt.subplots(figsize=(8, 0.45 * len(labels) * max(1, len(series) / 1.5) + 1.4))
    h = 0.8 / len(series)
    for k, (name, values) in enumerate(series.items()):
        ax.barh([i + k * h - 0.4 + h / 2 for i in range(len(labels))], values, h, label=name)
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    if len(series) > 1:
        ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--false-seeds", type=int, default=100)
    ap.add_argument("--out", default=os.path.join(ROOT, "livrables", "evaluation"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    seeds = list(range(a.seeds))
    with tempfile.TemporaryDirectory() as tmp:
        injections, runs = eval_injections(seeds, tmp)
        sections = {
            "detection": ("Détection des défauts injectés", injections),
            "derive": ("Dérive : faux positifs et rappel", eval_drift(seeds, a.false_seeds)),
            "integrite": ("Intégrité du journal", eval_integrity(seeds, tmp)),
            "isolation_forest": ("Comparaison avec Isolation Forest (valeurs aberrantes)", eval_isolation_forest(seeds)),
            "completude": ("Couverture, complétude et fiabilité", eval_completeness(runs)),
            "temps_agents": ("Temps moyen par agent (mode règles)", eval_timing(runs)),
            "surcout": ("Surcoût de la journalisation et de l'observabilité", eval_overhead(tmp)),
        }
    md = ["# Résultats de l'évaluation expérimentale", "",
          f"{len(seeds)} graines, 200 décisions par exécution, 3 défauts de chaque classe par exécution. "
          "Données synthétiques : ces chiffres mesurent le comportement du système sur des défauts connus, "
          "pas sa performance sur des données réelles.", ""]
    for key, (title, rows) in sections.items():
        with open(os.path.join(a.out, f"{key}.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        md += [f"## {title}", "", md_table(rows), ""]
    barh(os.path.join(a.out, "detection.png"), [r["Défaut injecté"] for r in injections],
         {k: [r[k] for r in injections] for k in ("Précision", "Rappel", "F1")}, "Détection des défauts injectés", "score")
    timing = sections["temps_agents"][1]
    barh(os.path.join(a.out, "temps_agents.png"), [r["Mission"] for r in timing],
         {"Moyenne": [r["Moyenne (ms)"] for r in timing]}, "Temps moyen par mission", "ms")
    cost = sections["surcout"][1]
    barh(os.path.join(a.out, "surcout.png"), [r["Configuration"] for r in cost],
         {"µs": [r["µs par décision"] for r in cost]}, "Coût d'enregistrement d'une décision", "µs par décision")
    md += ["## Graphiques", "", "![Détection](detection.png)", "", "![Temps](temps_agents.png)", "", "![Surcoût](surcout.png)", ""]
    with open(os.path.join(a.out, "evaluation.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
