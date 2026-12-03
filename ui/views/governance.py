"""Decision Explorer, Compliance Center, Risk Management, Human Oversight."""
import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from gov import inspector, privacy
from gov.remediation import ACTIONS as REMEDIES
from gov.remediation import PRIO
from gov.store import ACTIONS, PENDING
from ui import components as C
from ui import context, data, theme
from ui.theme import plot
from ui.views import shared

COLUMNS = {"decision_id": "Decision ID", "timestamp": "Timestamp", "agent": "Responsible Agent", "model_version": "Model Version",
           "outcome": "Outcome", "confidence": "Confidence Score", "risk_level": "Risk Level", "compliance": "Compliance Status",
           "review": "Human Review Status", "trace_id": "Trace ID", "span_id": "Span ID", "seq": "Entry"}
NIST = ("GOVERN", "MAP", "MEASURE", "MANAGE")


def rule_severity(rule_id: str) -> str:
    return PRIO[REMEDIES[rule_id][0]][1].lower()


def explorer_frame(audit) -> pd.DataFrame:
    frame = shared.decision_frame(audit)
    if frame.empty:
        return frame
    violated = {}
    for f in audit.findings:
        violated.setdefault(f["seq"], []).append(f["rule"])
    queued = {q["seq"]: q["statut"] for q in audit.queue}
    frame["compliance"] = [("Non contrôlé" if audit.comp is None else
                            "Non conforme : " + ", ".join(violated[s]) if s in violated else "Conforme") for s in frame["seq"]]
    frame["review"] = [queued.get(s) or {"done": "effectuée", "pending": "en attente"}.get(h, "aucune")
                       for s, h in zip(frame["seq"], frame["human_review"])]
    return frame


def decisions(audit):
    C.hero("Decision Explorer", "Recherche, filtres, export et dossier complet de chaque décision journalisée.",
           [(audit.source_label, theme.VIOLET)])
    frame = explorer_frame(audit)
    if frame.empty:
        st.warning("Aucune entrée lisible dans le journal.")
        return
    focus = st.session_state.pop("focus_decisions", None)
    if focus:
        st.session_state["focused_span"] = focus
        st.session_state["dx_query"] = focus
    a, b, c, d, e = st.columns([2, 1, 1, 1, 1])
    query = a.text_input("Recherche", placeholder="identifiant, span, trace, modèle…", key="dx_query")
    shown = frame
    for column, field, label in ((b, "outcome", "Résultat"), (c, "risk_level", "Risque"), (d, "compliance", "Conformité"),
                                 (e, "review", "Revue humaine")):
        chosen = column.multiselect(label, sorted(frame[field].dropna().astype(str).unique()), key=f"dx_{field}")
        if chosen:
            shown = shown[shown[field].astype(str).isin(chosen)]
    if query:
        text = shown.astype(str).agg(" ".join, axis=1).str.lower()
        shown = shown[text.str.contains(query.lower(), regex=False)]
    s1, s2, s3, s4 = st.columns([2, 1, 1, 1])
    order = s1.selectbox("Trier par", ["seq", "timestamp", "confidence", "latency_ms", "decision_id", "risk_level"],
                         format_func=lambda k: COLUMNS.get(k, "Latency (ms)"), key="dx_sort")
    descending = s2.toggle("Décroissant", key="dx_desc")
    size = s3.selectbox("Lignes par page", [15, 30, 100], key="dx_size")
    shown = shown.sort_values(order, ascending=not descending, kind="stable",
                              key=lambda col: col if pd.api.types.is_numeric_dtype(col) else col.astype(str))
    pages = max(1, -(-len(shown) // size))
    st.session_state["dx_page"] = min(st.session_state.get("dx_page", 1), pages)
    page = s4.number_input(f"Page (sur {pages})", 1, pages, key="dx_page")
    export = shown[[k for k in COLUMNS if k in shown]]
    window = export.iloc[(page - 1) * size: page * size]
    st.caption(f"{len(shown)} décision(s) sur {len(frame)}. Cochez une ligne pour ouvrir son dossier.")
    row = C.pick_row(window.rename(columns=COLUMNS).to_dict("records"), "dx_table") if len(window) else None
    x, y, _ = st.columns([1, 1, 4])
    x.download_button("Export CSV", export.to_csv(index=False), "decisions.csv", "text/csv", icon=":material/download:")
    y.download_button("Export JSON", export.to_json(orient="records", force_ascii=False, indent=2), "decisions.json",
                      "application/json", icon=":material/download:")
    if row is not None:
        st.session_state["focused_span"] = window.iloc[row]["span_id"]
    span_id = st.session_state.get("focused_span")
    if span_id in set(frame["span_id"]):
        _dossier(audit, span_id)


def _dossier(audit, span_id: str):
    entry = next(e for e in audit.entries if e["span_id"] == span_id)
    res = inspector.inspect(audit.inspection_state(), span_id)
    decision = privacy.mask_obj(res["decision"])
    st.divider()
    C.section(f"Dossier de la décision {res['decision_id']}")
    ok = res["integrite"]["hash_recalcule_ok"] and res["integrite"]["chainage_ok"]
    C.badges(("Hash vérifié", theme.GREEN) if ok else ("Chaînage rompu", theme.RED),
             (f"{len(res['violations'])} violation(s)", theme.RED if res["violations"] else theme.GREEN),
             (f"{len(res['anomalies'])} anomalie(s)", theme.ORANGE if res["anomalies"] else theme.GREEN))
    left, right = st.columns([3, 2])
    with left:
        C.kv([("Justification", decision.get("explanation") or "absente"),
              ("Sources de données", ", ".join(map(str, decision.get("data_sources") or [])) or "non déclarées"),
              ("Empreinte des entrées", decision.get("inputs_hash", "absente")), ("Trace ID", entry["trace_id"]),
              ("Span ID", entry["span_id"]), ("Hash précédent", entry["prev_hash"]), ("Hash", entry["hash"])],
             mono=("Empreinte des entrées", "Trace ID", "Span ID", "Hash précédent", "Hash"))
        C.table([{"Règle": r["rule"], "Intitulé": r["titre"], "Statut": "Conforme" if r["ok"] else "Violation",
                  "Détail": r["detail"], "AI Act": r["ai_act"], "NIST AI RMF": r["nist"]} for r in res["regles"]])
        t1, t2 = st.columns(2)
        with t1.expander("Métadonnées complètes"):
            st.json(decision)
        with t2.expander("Span OpenTelemetry"):
            st.json(res["span"] or {})
    with right:
        C.section("Cycle de vie")
        events = [("Décision émise", f"{decision.get('timestamp', '?')} · {decision.get('agent', '?')}", theme.CYAN),
                  ("Journalisée et chaînée", f"{entry['recorded_at']} · entrée {entry['seq']}", theme.BLUE),
                  ("Intégrité de l'entrée", "hash et chaînage cohérents" if ok else "incohérence détectée",
                   theme.GREEN if ok else theme.RED)]
        if audit.comp is not None:
            events.append(("Contrôle de conformité", ", ".join(res["violations"]) or "aucune violation",
                           theme.RED if res["violations"] else theme.GREEN))
        if audit.detected:
            events.append(("Détection d'anomalies", ", ".join(a["type"] for a in res["anomalies"]) or "aucune anomalie",
                           theme.ORANGE if res["anomalies"] else theme.GREEN))
        for s in audit.steps:
            for t in s["tools"]:
                if t["outil"] == "inspecter_decision" and t["args"].get("identifiant") in (span_id, res["decision_id"]):
                    events.append(("Enquête de l'agent", f"{s['titre']} (inspecter_decision)", theme.VIOLET))
        for q in audit.queue:
            if q["seq"] == entry["seq"]:
                events.append(("Placée en revue humaine", f"{q['priorite']} · " + " ; ".join(q["motifs"]), theme.ORANGE))
        for i in audit.interventions:
            if i["seq"] == entry["seq"]:
                events.append((f"Intervention : {ACTIONS[i['action']]}", f"{i['date']} · {i['auteur']} · {i['commentaire']}", theme.GREEN))
        C.timeline([(t, privacy.mask(str(d)), c) for t, d, c in events])


def compliance(audit):
    C.hero("Compliance Center", "Six règles déterministes mises en correspondance avec l'AI Act et le NIST AI RMF.")
    st.warning("Score indicatif calculé sur les seules règles implémentées : ce n'est pas une certification juridique.",
               icon=":material/gavel:")
    if audit.comp is None:
        st.error("Contrôle de conformité non exécuté pour cet audit.")
        return
    rules, stats = audit.comp["rules"], audit.comp["stats"]
    passed = sum(stats[r.id]["pass"] for r in rules)
    total = sum(stats[r.id]["pass"] + stats[r.id]["fail"] for r in rules)
    C.grid([C.kpi("Score des règles", C.percent(passed / total if total else None), "shield", theme.GREEN, "contrôles réussis / exécutés"),
            C.kpi("Contrôles réussis", passed, "shield", theme.GREEN, f"sur {total}"),
            C.kpi("Contrôles échoués", total - passed, "alert", theme.RED, f"{len(audit.bad_seqs)} décision(s) touchée(s)"),
            C.kpi("Revue humaine en attente", sum(q["statut"] == PENDING for q in audit.queue), "user", theme.ORANGE, "voir Human Oversight")])

    C.section("Matrice de conformité (cochez une règle pour le détail)")
    matrix = [{"Règle": r.id, "Intitulé": r.title, "AI Act": r.ai_act, "NIST AI RMF": r.nist,
               "Gravité": theme.SEVERITY_LABEL[rule_severity(r.id)], "Violations": stats[r.id]["fail"],
               "Réussite": 100 * stats[r.id]["pass"] / max(1, stats[r.id]["pass"] + stats[r.id]["fail"])} for r in rules]
    chosen = C.pick_row(matrix, "cc_matrix", column_config={
        "Réussite": st.column_config.ProgressColumn("Réussite", min_value=0, max_value=100, format="%.1f %%")})

    C.section("NIST AI RMF : GOVERN, MAP, MEASURE, MANAGE")
    cards = []
    for function, color in zip(NIST, (theme.BLUE, theme.VIOLET, theme.CYAN, theme.GREEN)):
        mine = [r for r in rules if re.search(rf"\b{function}\b", r.nist)]
        ok = sum(stats[r.id]["pass"] for r in mine)
        n = ok + sum(stats[r.id]["fail"] for r in mine)
        cards.append(C.kpi(function, C.percent(ok / n if n else None), "shield", color, ", ".join(r.id for r in mine),
                           tip="Taux de réussite des règles rattachées à cette fonction"))
    C.grid(cards)
    st.caption("MANAGE s'appuie aussi sur la détection d'anomalies, le journal chaîné et les recommandations.")

    left, right = st.columns(2)
    with left:
        C.section("Contrôles par article de l'AI Act")
        index = st.radio("Article", range(len(rules)), format_func=lambda i: rules[i].ai_act, horizontal=True, key="cc_article")
        rule = rules[chosen if chosen is not None else index]
        found = [f for f in audit.findings if f["rule"] == rule.id]
        C.kv([("Article", rule.ai_act), ("Contrôle", f"{rule.id} : {rule.title}"), ("NIST AI RMF", rule.nist),
              ("Résultat", f"{stats[rule.id]['pass']} conformes, {stats[rule.id]['fail']} violations"),
              ("Action corrective", REMEDIES[rule.id][1])])
        C.table([{"Décision": f["decision_id"], "Entrée": f["seq"], "Détail": f["detail"]} for f in found], "Aucune violation.")
    with right:
        C.section("Violations par gravité")
        counts = {}
        for f in audit.findings:
            counts[rule_severity(f["rule"])] = counts.get(rule_severity(f["rule"]), 0) + 1
        fig = go.Figure(go.Bar(x=[theme.SEVERITY_LABEL[s] for s in theme.SEVERITY_COLOR], y=[counts.get(s, 0) for s in theme.SEVERITY_COLOR],
                               marker_color=list(theme.SEVERITY_COLOR.values())))
        plot(fig, "cc_sev", 280)
    recommendations(audit)


def recommendations(audit):
    C.section("Recommandations correctives")
    if not audit.recos:
        (st.warning if audit.meta["errors"] else st.success)(
            "Non déterminées : audit incomplet." if audit.meta["errors"] else "Aucune action requise.")
    for x in audit.recos:
        C.alerts([(f"{x['priorite']} · {x['id']} · {x['declencheur']} : {x['action']}",
                   f"{x['proprietaire']} · délai {x['delai_jours']} j · {x['nb_decisions']} décision(s) · {x['references']}",
                   theme.PRIORITY_COLOR[x["priorite"]])], "")


def risk(audit):
    C.hero("Risk Management", "Exposition par niveau de risque, gravité des anomalies et actions prioritaires.")
    frame = explorer_frame(audit)
    if frame.empty:
        st.warning("Aucune entrée lisible dans le journal.")
        return
    high = frame[frame["risk_level"] == "high"]
    C.grid([C.kpi("Décisions à haut risque", len(high), "flame", theme.ORANGE),
            C.kpi("Refus à haut risque sans revue", sum(f["rule"] == "TR-03" for f in audit.findings) if audit.comp else "—",
                  "user", theme.RED, "règle TR-03"),
            C.kpi("Cas P0", sum(q["priorite"] == "P0" for q in audit.queue), "alert", theme.RED, "file de revue"),
            C.kpi("Cas P1", sum(q["priorite"] == "P1" for q in audit.queue), "alert", theme.ORANGE, "file de revue")])
    left, right = st.columns(2)
    with left:
        table = pd.crosstab(frame["risk_level"].fillna("non classé"), frame["compliance"].str.split(" :").str[0])
        plot(px.imshow(table, text_auto=True, color_continuous_scale=[theme.SIDEBAR, theme.BLUE, theme.VIOLET],
                       title="Niveau de risque × conformité", labels=dict(x="", y="", color="décisions")), "rk_matrix")
    with right:
        table = pd.crosstab(frame["risk_level"].fillna("non classé"), frame["outcome"].fillna("inconnu"))
        plot(px.imshow(table, text_auto=True, color_continuous_scale=[theme.SIDEBAR, theme.CYAN],
                       title="Niveau de risque × résultat", labels=dict(x="", y="", color="décisions")), "rk_outcome")
    shared.risk_heatmap(audit, "rk_heat")
    C.section("File des risques à traiter")
    C.table([{"Priorité": q["priorite"], "Décision": q["decision_id"], "Entrée": q["seq"], "Statut": q["statut"],
              "Motifs": privacy.mask(" ; ".join(q["motifs"]))} for q in audit.queue], "Aucun cas en file.")
    recommendations(audit)


def oversight(active):
    store = context.store()
    C.hero("Human Oversight Center", "Examiner, valider, rejeter ou demander une investigation. Chaque geste est chaîné au registre.")
    if active is None:
        st.info("Aucun audit enregistré. Lancez un audit pour alimenter la file de revue.")
        return
    audit = data.load(store, active.run_id)
    shared.banners(audit)
    st.caption(f"Audit {audit.run_id} · intégrité : {audit.check['reason']}")
    queue = audit.queue
    if not queue:
        (st.warning if audit.meta["errors"] else st.success)(
            "File non déterminée : audit incomplet." if audit.meta["errors"] else "Aucune décision ne nécessite une intervention.")
        return
    C.grid([C.kpi("Éléments à examiner", sum(q["statut"] == PENDING for q in queue), "user", theme.ORANGE),
            C.kpi("Traités", sum(q["statut"] != PENDING for q in queue), "shield", theme.GREEN),
            C.kpi("Priorité P0", sum(q["priorite"] == "P0" for q in queue), "flame", theme.RED)])
    status = st.multiselect("Filtrer par statut", [PENDING, *ACTIONS.values()], default=[PENDING], key="ho_status")
    shown = [q for q in queue if not status or q["statut"] in status]
    row = C.pick_row([{"N°": q["item"], "Priorité": q["priorite"], "Décision": q["decision_id"], "Entrée": q["seq"],
                       "Statut": q["statut"], "Motifs": privacy.mask(" ; ".join(q["motifs"]))} for q in shown], "ho_table") if shown else None
    by_item = {q["item"]: q for q in queue}
    options = [q["item"] for q in shown] or list(by_item)
    if row is not None:
        st.session_state["ho_item"] = shown[row]["item"]
    if st.session_state.get("ho_item") not in options:
        st.session_state["ho_item"] = options[0]
    item = st.selectbox("Élément examiné", options, key="ho_item",
                        format_func=lambda i: f"{i} · {by_item[i]['priorite']} · {by_item[i]['decision_id']} ({by_item[i]['statut']})")
    case = by_item[item]
    left, right = st.columns([3, 2])
    with left:
        C.alerts([(m.split(" : ")[0], privacy.mask(m), theme.PRIORITY_COLOR[case["priorite"]]) for m in case["motifs"]], "")
        decision = next((d for d in audit.decisions if d.get("decision_id") == case["decision_id"]), None)
        with st.expander("Décision telle que reçue", expanded=True):
            st.json(privacy.mask_obj(decision or {}))
    with right:
        with st.form("intervention", clear_on_submit=True):
            admin = context.settings()["admin"]
            author = st.text_input("Auteur", value=admin)
            action = st.radio("Action", list(ACTIONS), horizontal=True,
                              format_func={"valider": "Valider", "rejeter": "Rejeter", "investiguer": "Demander une investigation"}.get)
            comment = st.text_area("Commentaire")
            if st.form_submit_button("Enregistrer l'intervention", type="primary", icon=":material/draw:"):
                try:
                    store.add_intervention(audit.run_id, item, action, author, comment)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    C.section("Historique des interventions")
    C.table([{"Date": i["date"], "Auteur": i["auteur"], "Décision": i["decision_id"], "Action": ACTIONS[i["action"]],
              "Commentaire": privacy.mask(i["commentaire"])} for i in audit.interventions], "Aucune intervention enregistrée.")
    st.download_button("Rapport avec interventions (.md)", store.report_with_interventions(audit.run_id),
                       f"rapport_{audit.run_id}.md", "text/markdown", icon=":material/download:")
