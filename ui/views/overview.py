"""Executive Dashboard et Multi-Agent Architecture."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from gov import privacy
from gov.agents import AGENTS, MISSIONS, agent_card
from ui import components as C
from ui import context, data, graph, shell, theme
from ui.theme import plot
from ui.views import shared


def _kpis(audit):
    past = data.history(context.store(), audit)
    series = [a.metrics() for a in past]
    m = series[-1] if series else audit.metrics()
    previous = series[-2] if len(series) > 1 else None

    def note(key, fmt):
        if previous is None or m[key] is None or previous[key] is None:
            return "pas de tendance calculable"
        delta = m[key] - previous[key]
        arrow = "▲" if delta > 0 else "▼" if delta < 0 else "="
        return f"{arrow} {fmt(abs(delta))} vs audit précédent"

    def card(label, key, value, ico, color, tip, fmt=lambda d: f"{d:.0f}"):
        return C.kpi(label, value, ico, color, note(key, fmt), C.sparkline([x[key] for x in series], color), tip)

    integrity = {True: "Valide", False: "Compromise", None: "Non vérifiée"}[m["integrity"]]
    C.grid([
        card("Total Decisions", "total", m["total"], "decisions", theme.BLUE, "Entrées lisibles du journal"),
        card("Compliance Rate", "compliance", C.percent(m["compliance"]), "shield", theme.GREEN,
             "Part des décisions sans aucune violation des 6 règles implémentées (pas une certification)",
             lambda d: f"{d * 100:.1f} pt"),
        card("Detected Anomalies", "anomalies", "—" if m["anomalies"] is None else m["anomalies"], "alert", theme.ORANGE,
             "Anomalies signalées par le Détecteur-Anomalies"),
        card("Critical Risks", "critical", "—" if m["critical"] is None else m["critical"], "flame", theme.RED,
             "Anomalies de gravité critique"),
        card("Trace Coverage", "coverage", C.percent(m["coverage"]), "trace", theme.CYAN,
             "Entrées du journal reliées à un span OpenTelemetry exporté", lambda d: f"{d * 100:.1f} pt"),
        C.kpi("Journal Integrity", integrity, "lock", theme.GREEN if m["integrity"] else theme.RED,
              "chaîne SHA-256 + ancre, à la fin de l'audit", tip=audit.chain_reason or ""),
        card("Average Agent Latency", "latency", "—" if m["latency"] is None else f"{m['latency']:.0f} ms", "clock", theme.VIOLET,
             "Durée moyenne d'une étape d'agent", lambda d: f"{d:.0f} ms"),
        card("Human Review Pending", "pending", "—" if m["pending"] is None else m["pending"], "user", theme.ORANGE,
             "Éléments de la file de revue sans intervention"),
    ])
    return past


def dashboard(audit):
    C.hero("AI Governance Command Center",
           "Supervision, traçabilité et conformité des décisions algorithmiques par un système multi-agents.",
           [(f"Dernier audit : {audit.created_at[:19].replace('T', ' ')} UTC", theme.BLUE),
            (audit.source_label, theme.VIOLET),
            ("Audit complet", theme.GREEN) if not audit.meta["errors"] else ("Audit incomplet", theme.RED)])
    st.button("Launch Governance Audit", type="primary", icon=":material/rocket_launch:", key="hero_launch",
              on_click=shell.launch_default, help="Relance le scénario et les réglages du menu de la barre supérieure")
    shared.banners(audit)
    past = _kpis(audit)

    frame = shared.decision_frame(audit)
    C.section("Activité des décisions")
    left, right = st.columns([2, 1])
    times = pd.to_datetime(frame.get("timestamp"), errors="coerce", utc=True, format="ISO8601") if len(frame) else pd.Series(dtype="datetime64[ns, UTC]")
    with left:
        if times.notna().any():
            width = max((times.max() - times.min()) / 40, pd.Timedelta(minutes=1)).ceil("min")
            counts = frame.assign(t=times.dt.floor(width)).dropna(subset=["t"]).groupby(["t", "outcome"]).size().reset_index(name="n")
            plot(px.bar(counts, x="t", y="n", color="outcome", color_discrete_map={"accord": theme.BLUE, "refus": theme.VIOLET},
                        title="Décisions dans le temps", labels={"t": "", "n": "décisions", "outcome": ""}), "d_time")
        else:
            st.info("Aucun horodatage exploitable.")
    with right:
        if audit.comp:
            ko = len(audit.bad_seqs)
            fig = go.Figure(go.Pie(labels=["Conformes", "Non conformes"], values=[len(audit.entries) - ko, ko], hole=.68,
                                   marker_colors=[theme.GREEN, theme.RED], sort=False))
            fig.update_layout(title="Conformité des décisions", annotations=[dict(
                text=C.percent(audit.metrics()["compliance"]), showarrow=False, font_size=24)])
            plot(fig, "d_donut")
        else:
            st.warning("Contrôle de conformité non exécuté.")

    left, right = st.columns([2, 1])
    with left:
        window = audit.config["window"]
        if len(frame):
            fig = go.Figure()
            for outcome, color, label in (("accord", theme.BLUE, "Taux d'acceptation"), ("refus", theme.VIOLET, "Taux de refus")):
                rate = (frame["outcome"] == outcome).astype(float).rolling(window, min_periods=window // 2).mean()
                fig.add_scatter(x=frame["seq"], y=rate, name=label, line=dict(color=color, width=2.4))
            fig.update_layout(title=f"Acceptation et refus (fenêtre glissante de {window})", yaxis=dict(tickformat=".0%", range=[0, 1]))
            plot(fig, "d_rates")
    with right:
        if not audit.detected:
            st.warning("Détection d'anomalies non exécutée.")
        else:
            counts = pd.Series([a.severity for a in audit.anomalies], dtype=object).value_counts()
            order = [s for s in theme.SEVERITY_COLOR]
            fig = go.Figure(go.Bar(x=[theme.SEVERITY_LABEL[s] for s in order], y=[int(counts.get(s, 0)) for s in order],
                                   marker_color=[theme.SEVERITY_COLOR[s] for s in order]))
            fig.update_layout(title="Anomalies par gravité")
            plot(fig, "d_sev")

    C.section("Posture de gouvernance")
    left, right = st.columns([2, 1])
    with left:
        shared.risk_heatmap(audit, "d_heat")
    with right:
        if audit.comp:
            rates = [100 * s["pass"] / max(1, s["pass"] + s["fail"]) for s in (audit.comp["stats"][r.id] for r in audit.comp["rules"])]
            names = [f"{r.id} {r.ai_act}" for r in audit.comp["rules"]]
            fig = go.Figure(go.Scatterpolar(r=rates + rates[:1], theta=names + names[:1], fill="toself", line_color=theme.CYAN))
            fig.update_layout(title="Couverture des contrôles (% de réussite)", polar_radialaxis_range=[0, 100], showlegend=False)
            plot(fig, "d_radar")

    left, right = st.columns([2, 1])
    with left:
        rows = [{"audit": a.created_at[5:19].replace("T", " "), "agent": s["titre"], "ms": s["duree_ms"]} for a in past for s in a.steps]
        if rows:
            perf = pd.DataFrame(rows).groupby(["audit", "agent"], as_index=False)["ms"].sum()
            fig = px.line(perf, x="audit", y="ms", color="agent", markers=True, title="Performances des agents par audit",
                          labels={"audit": "", "ms": "ms", "agent": ""})
            fig.update_xaxes(type="category")
            plot(fig, "d_perf")
    with right:
        C.section("Dernières alertes")
        ranked = sorted(audit.anomalies, key=lambda a: (list(theme.SEVERITY_COLOR).index(a.severity), -a.seq))
        items = [(f"{e['agent']} en échec", e["erreur"], theme.RED) for e in audit.meta["errors"]]
        items += [(f"{a.id} · {a.kind}", privacy.mask(a.detail), theme.SEVERITY_COLOR[a.severity]) for a in ranked]
        C.alerts(items[:6], "Aucune alerte." if audit.detected else "Détection non exécutée.")


NODE_INFO = {
    "systeme": "Système de décision supervisé (scoring de crédit simulé, ou vos décisions importées). Il n'est pas piloté par la plateforme.",
    "orchestrateur": "Choisit la mission suivante selon l'état de l'audit (graphe LangGraph) ; les garde-fous imposent les étapes obligatoires.",
    "journaux": "Journal JSONL chaîné SHA-256, ancre anti-troncature, base SQLite et registre chaîné global.",
    "otel": "Chaque agent, outil, message, décision et routage produit un span exporté dans traces.jsonl.",
    "humain": "File des cas à examiner ; chaque intervention est ajoutée au registre chaîné.",
}


def architecture(audit):
    C.hero("Multi-Agent Architecture", "Échanges réellement enregistrés pendant l'audit actif.",
           [(label, color) for label, color in graph.STATUS.values()])
    clicked = graph.render(audit)
    keys = list(graph.NODES)
    if clicked in keys and clicked != st.session_state.get("last_click"):
        st.session_state["node_pick"] = st.session_state["last_click"] = clicked
    node = st.selectbox("Composant détaillé", keys, format_func=lambda k: graph.NODES[k][0], key="node_pick",
                        index=keys.index("journaliseur") if "node_pick" not in st.session_state else 0)
    if node in AGENTS:
        agent_detail(audit, node)
    else:
        st.info(NODE_INFO[node], icon=":material/info:")
        if node == "orchestrateur":
            C.table([{"Étape": s["ordre"], "Mission": s["mission_titre"], "Routage": s["routage"], "Justification": s["raison"]}
                     for s in audit.steps])
        if audit.meta.get("skipped"):
            st.caption("Missions non exécutées : " + ", ".join(MISSIONS[m].titre for m in audit.meta["skipped"]))


def agent_detail(audit, key: str):
    card = agent_card(key)
    steps = [s for s in audit.steps if s["agent"] == key]
    status, ms = graph.agent_states(audit.steps)[key]
    C.badges((graph.STATUS[status][0], graph.STATUS[status][1]), (card["role"], theme.BLUE),
             (f"{ms:.0f} ms" if ms is not None else "non sollicité", theme.VIOLET))
    tabs = st.tabs(["Instructions et outils", "Entrées et sorties", "Appels d'outils", "Messages", "Traces"])
    with tabs[0]:
        C.kv([("Objectif", card["objectif"]), ("Instructions", card["instructions"]), ("Outils", ", ".join(card["outils"])),
              ("Contexte consulté", " ; ".join(card["contexte"])), ("Missions", ", ".join(card["missions"]))], mono=("Outils",))
    with tabs[1]:
        if not steps:
            st.info("Cet agent n'a pas été sollicité.")
        for s in steps:
            st.markdown(f"**{s['ordre']}. {s['mission_titre']}** · mode `{s['mode']}` · {s['duree_ms']} ms")
            C.kv([("Entrée (justification)", s["raison"]), ("Sortie", privacy.mask(s["resume"]))])
            if s.get("erreur_llm"):
                st.warning(s["erreur_llm"])
    with tabs[2]:
        calls = [(s, t) for s in steps for t in s["tools"]]
        if not calls:
            st.info("Aucun appel d'outil.")
        for i, (s, t) in enumerate(calls):
            with st.expander(f"{t['outil']} · {s['mission_titre']}" + (" · BLOQUÉ" if t.get("bloque") else "")):
                st.json(privacy.mask_obj({"arguments": t["args"], "resultat": t["resultat"]}), expanded=2)
    with tabs[3]:
        C.table([{"#": m["ordre"], "De": m["expediteur"], "À": m["destinataire"], "Type": m["type"],
                  "Contenu": str(privacy.mask_obj(m["contenu"])) if m["contenu"] else "non conservé"}
                 for m in audit.messages if card["titre"] in (m["expediteur"], m["destinataire"])], "Aucun message.")
    with tabs[4]:
        C.table([{"Span": s["name"], "span_id": s["span_id"], "Durée (ms)": round(s["duration_ms"], 3), "Statut": s["status"]}
                 for s in audit.spans if s["agent"] == key and s["name"] != "algorithmic_decision"], "Aucune trace.")
