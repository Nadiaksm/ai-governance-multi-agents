"""Audit Simulation Lab, Audit Reports, Audit History, System Settings."""
import io
import json
import os
import tempfile
import zipfile

import plotly.graph_objects as go
import streamlit as st

from gov import report_center
from gov.agents import MISSIONS
from gov.demo_system import generate_decisions
from gov.pdf import markdown_to_pdf
from gov.simulation import INCIDENTS, ground_truth, simulate
from gov.store import PENDING
from main import run
from ui import components as C
from ui import context, data, theme
from ui.theme import plot
from ui.views import shared

PRESETS = {
    "Normal Execution": ([], None, None),
    "Missing Explanation": (["explication"], None, None),
    "Duplicate Decisions": (["doublon"], None, None),
    "Abnormal Latency": (["latence"], None, None),
    "High-Risk Decision Without Human Review": (["supervision"], None, None),
    "Decision Drift": (["derive"], None, None),
    "Journal Tampering": ([], "modification", None),
    "Agent Execution Failure": ([], None, "anomalies"),
    "Scénario personnalisé": (["explication", "supervision"], None, None),
}


def _preset():
    kinds, tamper, fail = PRESETS[st.session_state["lab_preset"]]
    st.session_state.update(lab_kinds=list(kinds), lab_tamper=tamper or "aucune", lab_fail=fail or "aucune")


def lab(audit):
    C.hero("Audit Simulation Lab", "Injectez des incidents, exécutez réellement les agents et comparez avec la vérité terrain.",
           [("Données simulées", theme.VIOLET)])
    if "lab_preset" not in st.session_state:
        st.session_state["lab_preset"] = "Missing Explanation"
        _preset()
    st.selectbox("Scénario", list(PRESETS), key="lab_preset", on_change=_preset)
    a, b, c = st.columns(3)
    n = a.slider("Nombre de décisions", 50, 1000, 200, step=50, key="lab_n")
    rate = b.slider("Taux d'anomalies injectées (%)", 0, 20, 4, key="lab_rate",
                    help="Réparti entre les incidents ponctuels. La dérive occupe un bloc contigu quel que soit le taux.")
    seed = c.number_input("Graine aléatoire", value=42, step=1, key="lab_seed")
    a, b, c = st.columns(3)
    kinds = a.multiselect("Types d'incidents", list(INCIDENTS), format_func=lambda k: INCIDENTS[k][0], key="lab_kinds")
    tamper = b.selectbox("Falsification du journal", ["aucune", "modification", "suppression_fin", "suppression_milieu"], key="lab_tamper")
    fail = c.selectbox("Panne d'agent simulée", ["aucune", *MISSIONS], key="lab_fail",
                       format_func=lambda k: "aucune" if k == "aucune" else MISSIONS[k].titre)
    if st.button("Run Simulation", type="primary", icon=":material/rocket_launch:", key="lab_run"):
        try:
            _simulate(n, int(seed), rate / 100, kinds, tamper, None if fail == "aucune" else fail)
        except Exception as e:
            st.error(f"La simulation a échoué : {type(e).__name__}: {e}", icon=":material/error:")
            return
        st.rerun()
    last = st.session_state.get("lab_result")
    if last:
        _results(last)


def _simulate(n, seed, rate, kinds, tamper, fail):
    decisions, injected = simulate(n, seed, rate, kinds)
    config = {k: context.settings()[k] for k in ("z_thr", "drift_thr", "conf_min")}
    with tempfile.TemporaryDirectory() as tmp:  # référence « avant » : mêmes données sans aucun incident
        base = run(decisions=generate_decisions(n, seed, inject=()), out=tmp, tamper="aucune", config=config)
        before = _summary(base["entries"], base["comp"], base["anomalies"], len(base["review"]), base["chain_ok"])
    result = context.execute(decisions=decisions, tamper=tamper, fail_mission=fail, label="simulation")
    state = result["state"]
    after = _summary(result["entries"], result["comp"], result["anomalies"], len(result["review"]), result["chain_ok"])
    st.session_state["lab_result"] = {
        "run_id": result["run_id"], "before": before, "after": after, "fail": fail,
        "truth": ground_truth(injected, (state.comp or {}).get("findings", []), state.anomalies)}


def _summary(entries, comp, anomalies, review, chain_ok) -> dict:
    return {"Décisions": len(entries), "Non-conformités": None if comp is None else len(comp["findings"]),
            "Anomalies": anomalies, "Cas à examiner": review,
            "Refus": sum(e["decision"].get("outcome") == "refus" for e in entries),
            "Journal intègre": {True: "oui", False: "non", None: "non vérifié"}[chain_ok]}


def _results(last):
    store = context.store()
    if last["run_id"] not in {r["run_id"] for r in store.runs()}:
        return
    audit = data.load(store, last["run_id"])
    C.section(f"Résultat de la simulation {last['run_id']}")
    shared.banners(audit)
    C.section("Interventions des agents")
    C.timeline([(f"{s['ordre']}. {s['titre']} : {s['mission_titre']}", f"{s['statut']} · {s['duree_ms']} ms · {s['resume'][:220]}",
                 theme.GREEN if s["statut"] == "ok" else theme.RED) for s in audit.steps])
    if last["truth"]:
        C.section("Incidents injectés et retrouvés")
        C.table([{"Incident": r["incident"], "Constat attendu": r["constat"], "Injectés": r["injectes"],
                  "Détectés": r["detectes"] if not last["fail"] else f"{r['detectes']} (audit incomplet)"} for r in last["truth"]])
        st.caption("La dérive est comptée comme un seul incident (signalée par fenêtre).")
    C.section("Avant / après (référence : mêmes données sans incident)")
    C.table([{"Indicateur": k, "Avant": "—" if v is None else str(v),
              "Après": "—" if last["after"][k] is None else str(last["after"][k])} for k, v in last["before"].items()])
    keys = ["Non-conformités", "Anomalies", "Cas à examiner"]
    fig = go.Figure([go.Bar(name=name, x=keys, y=[last[side][k] for k in keys], marker_color=color)
                     for name, side, color in (("Avant", "before", theme.BLUE), ("Après", "after", theme.ORANGE))])
    plot(fig, "lab_compare", 300)
    C.section("Alertes détectées")
    C.alerts([(f"{a.id} · {a.kind}", a.detail, theme.SEVERITY_COLOR[a.severity]) for a in audit.anomalies[:8]],
             "Aucune anomalie." if audit.detected else "Détection non exécutée.")
    report = report_center.build(audit)
    st.download_button("Rapport final (PDF)", report_center.to_pdf(report), f"simulation_{audit.run_id}.pdf", "application/pdf",
                       icon=":material/download:")
    st.info("La simulation est devenue l'audit actif : toutes les pages affichent ses résultats.", icon=":material/info:")


def archive(out: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(out)):
            z.write(os.path.join(out, name), name)
    return buf.getvalue()


def _downloads(audit, prefix: str):
    store = context.store()
    report = report_center.build(audit)
    full = store.report_with_interventions(audit.run_id)
    a, b, c, d = st.columns(4)
    a.download_button("PDF (11 sections)", report_center.to_pdf(report), f"governai_{audit.run_id}.pdf", "application/pdf",
                      type="primary", icon=":material/picture_as_pdf:", width="stretch", key=f"{prefix}pdf")
    b.download_button("Markdown", report_center.to_markdown(report), f"governai_{audit.run_id}.md", "text/markdown",
                      icon=":material/description:", width="stretch", key=f"{prefix}md")
    c.download_button("JSON", report_center.to_json(report), f"governai_{audit.run_id}.json", "application/json",
                      icon=":material/data_object:", width="stretch", key=f"{prefix}json")
    d.download_button("Données de l'audit (ZIP)", archive(audit.out), f"audit_{audit.run_id}.zip", "application/zip",
                      icon=":material/folder_zip:", width="stretch", key=f"{prefix}zip")
    e, f, _ = st.columns([1, 1, 2])
    e.download_button("Rapport de l'agent (PDF)", markdown_to_pdf(full), f"rapport_{audit.run_id}.pdf", "application/pdf",
                      width="stretch", key=f"{prefix}apdf")
    f.download_button("Rapport de l'agent (.md)", full, f"rapport_{audit.run_id}.md", "text/markdown", width="stretch", key=f"{prefix}amd")
    st.caption("Le ZIP contient les décisions brutes (non masquées) : à diffuser avec précaution.")
    return report, full


def reports(audit):
    C.hero("Reports Center", "Rapports générés à partir des résultats enregistrés de l'audit actif.",
           [(audit.run_id, theme.BLUE), (audit.source_label, theme.VIOLET)])
    shared.banners(audit)
    report, full = _downloads(audit, "rp_")
    structured, agent = st.tabs(["Rapport structuré", "Rapport rédigé par l'agent"])
    with structured:
        with st.container(border=True):
            st.markdown(report_center.to_markdown(report))
    with agent:
        with st.container(border=True):
            st.markdown(full)


def _duration(steps):
    if not steps:
        return "—"
    ms = sum(s["duree_ms"] for s in steps)
    if ms < 1000:
        return f"{ms:.0f} ms"
    if ms < 60000:
        return f"{ms / 1000:.1f} s"
    return f"{int(ms // 60000)} min {int(ms % 60000 // 1000):02d} s"


def history(_audit):
    C.hero("Audit History", "Tous les audits enregistrés ; aucun n'est écrasé.")
    store = context.store()
    runs = store.runs()
    if not runs:
        st.info("Aucun audit enregistré. Lancez un audit pour commencer.")
        return
    labels = {True: "valide", False: "compromis", None: "non vérifié"}

    def count(v):
        return "—" if v is None else str(v)

    C.table([{"Audit": r["run_id"], "Date (UTC)": r["created_at"][:19].replace("T", " "), "Scénario": r["scenario"],
              "Durée": _duration(store.results(r["run_id"], "etape")), "Journal": labels[r["meta"]["chain_ok"]],
              "Non-conformités": count(r["meta"]["violations"]), "Anomalies": count(r["meta"]["anomalies"]),
              "À examiner": sum(q["statut"] == PENDING for q in store.queue(r["run_id"])),
              "Complet": "Non" if r["meta"]["errors"] else "Oui"} for r in runs])
    names = {r["run_id"]: f"{r['run_id']} · {r['scenario']}" for r in runs}
    run_id = st.selectbox("Audit à consulter", list(names), format_func=names.get, key="hs_run")
    check = store.verify_run(run_id)
    (st.success if check["ok"] else st.error)(("Intégrité vérifiée : " if check["ok"] else "Altération détectée : ") + check["reason"])
    if not os.path.isdir(store.run(run_id)["out_dir"]):
        st.error("Dossier de l'audit introuvable.")
        return
    if st.button("Définir comme audit actif", icon=":material/visibility:", key="hs_activate"):
        st.session_state["run_id"] = run_id
        st.rerun()
    _, full = _downloads(data.load(store, run_id), "hs_")
    with st.expander("Lire le rapport"):
        st.markdown(full)


def settings(_audit):
    C.hero("System Settings", "Modèle de langage, seuils de détection et profil. Appliqués au prochain audit.")
    cfg = context.settings()

    def bind(widget, key, label, *args, **kw):
        cfg[key] = widget(label, *args, value=cfg[key], **kw)

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**Modèle de langage (Ollama, local)**")
        bind(st.toggle, "use_llm", "Utiliser un LLM local")
        bind(st.toggle, "fast", "Mode rapide (LLM uniquement pour le résumé final)", disabled=not cfg["use_llm"])
        bind(st.text_input, "model", "Modèle", disabled=not cfg["use_llm"])
        bind(st.text_input, "host", "Hôte Ollama", disabled=not cfg["use_llm"])
        if st.button("Tester la connexion", icon=":material/lan:", key="st_probe"):
            context.llm_status.clear()
            ok, status = context.llm_status(cfg["model"], cfg["host"])
            (st.success if ok else st.warning)(status)
    with right, st.container(border=True):
        st.markdown("**Seuils de détection**")
        cfg["z_thr"] = st.slider("Seuil z-score robuste", 2.0, 8.0, cfg["z_thr"], 0.5)
        cfg["drift_thr"] = st.slider("Écart minimal de dérive", 0.05, 0.6, cfg["drift_thr"], 0.05)
        cfg["conf_min"] = st.slider("Confiance minimale sans revue humaine", 0.3, 0.9, cfg["conf_min"], 0.05)
        st.markdown("**Profil**")
        bind(st.text_input, "admin", "Nom de l'administrateur")
    st.caption("Les réglages durent le temps de la session du navigateur.")
    C.kv([("Dossier de données", os.path.abspath(context.store().root)), ("Registre", context.store().verify_registry()["reason"]),
          ("Version", theme.APP_VERSION), ("Format des réglages", json.dumps({k: cfg[k] for k in ("z_thr", "drift_thr", "conf_min")}))],
         mono=("Dossier de données",))
