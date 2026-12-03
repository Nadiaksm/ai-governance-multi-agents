"""OpenTelemetry Explorer, Agent Activity, Anomaly Detection, Audit Trail."""
import csv
import json
import os
import shutil
import tempfile
from collections import Counter
from html import escape

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from gov import privacy
from gov.agents import AGENTS
from gov.journal import GENESIS, compute_hash, read_journal, verify_with_anchor
from gov.tamper import KINDS, apply_tamper
from ui import components as C
from ui import graph, theme
from ui.theme import plot
from ui.views import overview, shared

SPAN_KEYS = ("name", "trace_id", "span_id", "parent_id", "start_ns", "end_ns", "attributes", "status", "events")
AGENT_COLORS = {"orchestrateur": theme.MUTED, "journaliseur": theme.GREEN, "verificateur": theme.BLUE,
                "detecteur": theme.VIOLET, "redacteur": theme.CYAN}


def agent_name(key):
    return AGENTS[key].titre if key in AGENTS else "Orchestrateur"


def to_jsonl(spans) -> str:
    return "".join(json.dumps(privacy.mask_obj({k: s[k] for k in SPAN_KEYS}), ensure_ascii=False) + "\n" for s in spans)


def telemetry(audit):
    C.hero("OpenTelemetry Explorer", "Traces réellement exportées pendant l'exécution des agents.")
    spans = audit.spans
    if not spans:
        st.warning("Aucune trace exportée pour cet audit.")
        return
    errors = sum(s["status"] == "ERROR" for s in spans)
    origin = min(s["start_ns"] for s in spans)
    C.grid([C.kpi("Spans", len(spans), "trace", theme.CYAN), C.kpi("Traces", len({s["trace_id"] for s in spans}), "trace", theme.BLUE),
            C.kpi("Erreurs", errors, "alert", theme.RED if errors else theme.GREEN),
            C.kpi("Appels d'outils", sum(s["name"].startswith("tool.") for s in spans), "decisions", theme.VIOLET),
            C.kpi("Durée totale", f"{(max(s['end_ns'] for s in spans) - origin) / 1e6:.1f} ms", "clock", theme.CYAN)])
    st.caption("Les appels au LLM ne produisent pas de span dédié : aucune métrique LLM n'est affichée.")
    a, b, c, d = st.columns(4)
    agents = a.multiselect("Agent", sorted({s["agent"] for s in spans}), format_func=agent_name, key="ot_agent")
    statuses = b.multiselect("Statut", sorted({s["status"] for s in spans}), key="ot_status",
                             help="UNSET = terminé sans erreur déclarée")
    minimum = c.number_input("Durée minimale (ms)", 0.0, step=0.1, key="ot_min")
    decision = d.text_input("Identifiant de décision", key="ot_decision")
    detail = st.toggle("Inclure les spans de décision et de message", key="ot_all")

    selected = spans
    if decision:
        ids = {e["span_id"] for e in audit.entries if str(e["decision"].get("decision_id")) == decision.strip()}
        keep, by_id = set(), audit.span_ids
        for sid in ids:
            while sid in by_id:  # le span de la décision et toute sa lignée
                keep.add(sid)
                sid = by_id[sid]["parent_id"]
        selected = [s for s in spans if s["span_id"] in keep]
    elif not detail:
        selected = [s for s in spans if s["name"] not in ("algorithmic_decision", "agent.message")]
    selected = [s for s in selected if (not agents or s["agent"] in agents) and (not statuses or s["status"] in statuses)
                and s["duration_ms"] >= minimum]
    if not selected:
        st.info("Aucun span ne correspond aux filtres.")
        return
    shown = selected[:150]
    if len(selected) > len(shown):
        st.caption(f"Waterfall limité aux 150 premiers spans sur {len(selected)} ; affinez les filtres pour voir les suivants.")
    labels = [f"{'  ' * s['depth']}{s['name']} · {s['span_id'][:6]}" for s in shown]
    fig = go.Figure(go.Bar(
        y=labels, orientation="h", base=[(s["start_ns"] - origin) / 1e6 for s in shown],
        x=[s["duration_ms"] for s in shown], customdata=[[s["span_id"], agent_name(s["agent"]), s["duration_ms"]] for s in shown],
        marker=dict(color=[theme.RED if s["status"] == "ERROR" else AGENT_COLORS[s["agent"]] for s in shown],
                    line=dict(width=1, color=[theme.RED if s["status"] == "ERROR" else AGENT_COLORS[s["agent"]] for s in shown])),
        hovertemplate="%{customdata[1]}<br>%{customdata[2]:.3f} ms<br>span %{customdata[0]}<extra></extra>"))
    fig.update_layout(title="Waterfall (cliquez sur une barre)", xaxis_title="ms depuis le début de la trace",
                      yaxis=dict(autorange="reversed", tickfont=dict(family="JetBrains Mono, monospace", size=11)))
    event = plot(fig, "ot_waterfall", 130 + 21 * len(shown), on_select="rerun", selection_mode="points")
    st.caption("Couleurs : " + ", ".join(agent_name(k) for k in AGENT_COLORS) + " ; rouge = erreur.")
    points = event.selection.points if event else []
    ids = [s["span_id"] for s in selected]
    if points and points[0].get("point_index", len(shown)) < len(shown):
        clicked = shown[points[0]["point_index"]]["span_id"]
        if clicked != st.session_state.get("ot_clicked"):
            st.session_state["ot_pick"] = st.session_state["ot_clicked"] = clicked
    if st.session_state.get("ot_pick") not in ids:
        st.session_state["ot_pick"] = ids[0]
    by_id = {s["span_id"]: s for s in selected}
    pick = st.selectbox("Span sélectionné", ids, key="ot_pick",
                        format_func=lambda i: f"{by_id[i]['name']} · {i} · {by_id[i]['duration_ms']:.3f} ms")
    span = by_id[pick]
    C.kv([("Trace ID", span["trace_id"]), ("Span ID", span["span_id"]), ("Parent Span ID", span["parent_id"] or "(racine)"),
          ("Agent", agent_name(span["agent"])), ("Début", pd.to_datetime(span["start_ns"], unit="ns", utc=True)),
          ("Durée", f"{span['duration_ms']:.3f} ms"), ("Statut", span["status"])], mono=("Trace ID", "Span ID", "Parent Span ID"))
    x, y = st.columns(2)
    x.markdown("**Attributs**")
    x.json(privacy.mask_obj(span["attributes"]))
    y.markdown("**Événements et erreurs**")
    y.json(privacy.mask_obj(span["events"]))
    C.section("Spans filtrés")
    C.table([{"Span": "· " * s["depth"] + s["name"], "Agent": agent_name(s["agent"]), "Span ID": s["span_id"],
              "Parent": s["parent_id"] or "(racine)", "Début (ms)": round((s["start_ns"] - origin) / 1e6, 3),
              "Durée (ms)": round(s["duration_ms"], 3), "Statut": s["status"]} for s in selected])
    x, y, _ = st.columns([1, 1, 3])
    x.download_button("Traces filtrées (JSONL)", to_jsonl(selected), "traces_filtrees.jsonl", icon=":material/download:")
    y.download_button("Toutes les traces (JSONL)", to_jsonl(spans), "traces.jsonl", icon=":material/download:")


def activity(audit):
    C.hero("Agent Activity", "Missions, durées, appels d'outils et messages de chaque agent.")
    shared.banners(audit)
    states = graph.agent_states(audit.steps)
    C.grid([f'<div class="card"><b>{escape(AGENTS[k].titre)}</b><br>{C.badge(*graph.STATUS[s])}'
            f'<div class="muted">{"—" if ms is None else f"{ms:.0f} ms"} · {sum(x["agent"] == k for x in audit.steps)} mission(s)</div></div>'
            for k, (s, ms) in states.items()])
    if audit.steps:
        frame = pd.DataFrame([{"Mission": f"{s['ordre']}. {s['mission_titre']}", "Agent": s["titre"], "ms": s["duree_ms"]} for s in audit.steps])
        fig = px.bar(frame, x="ms", y="Mission", color="Agent", orientation="h", title="Durée de chaque étape")
        fig.update_yaxes(categoryorder="array", categoryarray=frame["Mission"][::-1])
        plot(fig, "ac_steps", 300)
    for x in audit.agent_alerts:
        C.alerts([(f"{x['id']} · {x['description']}", x["recommandation"], theme.SEVERITY_COLOR[x["severite"]])], "")
    key = st.segmented_control("Agent détaillé", list(AGENTS), format_func=agent_name, default="journaliseur", key="ac_agent")
    overview.agent_detail(audit, key or "journaliseur")


# ------------------------------------------------------------------------------------------------- anomalies
def category(kind: str) -> str:
    if kind in ("integrite_journal", "troncature_journal"):
        return "Falsification"
    if kind.startswith(("outlier_", "derive_")):
        return "Statistique"
    if kind in ("agent_inhabituel", "id_duplique", "horodatage_incoherent"):
        return "Comportementale"
    return "Qualité des données"


def method(kind: str, config: dict) -> str:
    if kind.startswith("outlier_"):
        return f"z-score robuste (médiane et écart absolu médian), seuil {config['z_thr']}"
    if kind.startswith("derive_"):
        return (f"test exact de Fisher par fenêtre de {config['window']} avec correction de Bonferroni, "
                f"écart minimal {config['drift_thr']:.0%}")
    if category(kind) == "Falsification":
        return "recalcul de la chaîne SHA-256 et comparaison avec l'ancre"
    return "règle déterministe sur les champs et la séquence des décisions"


def anomalies(audit):
    C.hero("Anomaly Detection Center", "Incidents statistiques, comportementaux, de qualité des données et d'intégrité.")
    if not audit.detected:
        st.error("Détection d'anomalies non exécutée pour cet audit.")
        return
    items = audit.anomalies
    cats = Counter(category(a.kind) for a in items)
    C.grid([C.kpi("Anomalies", len(items), "alert", theme.ORANGE),
            C.kpi("Critiques", sum(a.severity == "critique" for a in items), "flame", theme.RED),
            C.kpi("Statistiques", cats["Statistique"], "trace", theme.BLUE),
            C.kpi("Comportementales", cats["Comportementale"], "user", theme.VIOLET),
            C.kpi("Falsifications", cats["Falsification"], "lock", theme.RED if cats["Falsification"] else theme.GREEN)])
    for a in items:
        if category(a.kind) == "Falsification":
            st.error(f"Tentative de falsification détectée ({a.id}) : {a.detail}", icon=":material/gpp_bad:")
    for x in audit.agent_alerts:
        st.warning(f"Comportement d'un agent de gouvernance : {x['description']}", icon=":material/smart_toy:")
    if not items:
        st.success("Aucune anomalie détectée.")
    else:
        _anomaly_charts(audit, items)
        _anomaly_detail(audit, items)
    _series(audit)
    _comparison()


def _anomaly_charts(audit, items):
    frame = pd.DataFrame([{"Entrée": a.seq, "Type": a.kind, "Gravité": a.severity, "Catégorie": category(a.kind),
                           "Détail": privacy.mask(a.detail)} for a in items])
    located = frame[frame["Entrée"] >= 0]
    if len(located):
        fig = px.scatter(located, x="Entrée", y="Catégorie", color="Gravité", color_discrete_map=theme.SEVERITY_COLOR,
                         hover_data=["Type", "Détail"], title="Timeline des anomalies (position dans le journal)")
        fig.update_traces(marker=dict(size=12, symbol="diamond"))
        fig.update_xaxes(range=[-2, max(len(audit.entries), 1) + 2])
        plot(fig, "an_timeline", 280)
    left, right = st.columns([1, 2])
    with left:
        counts = frame["Catégorie"].value_counts()
        fig = go.Figure(go.Pie(labels=counts.index.tolist(), values=counts.tolist(), hole=.6))
        fig.update_layout(title="Répartition par catégorie")
        plot(fig, "an_cat", 340)
    with right:
        shared.risk_heatmap(audit, "an_heat")


def _anomaly_detail(audit, items):
    C.section("Incidents (cochez une ligne pour le dossier)")
    levels = st.multiselect("Gravité", list(theme.SEVERITY_COLOR), format_func=theme.SEVERITY_LABEL.get, key="an_sev")
    shown = sorted((a for a in items if not levels or a.severity in levels), key=lambda a: list(theme.SEVERITY_COLOR).index(a.severity))
    if not shown:
        st.info("Aucune anomalie de cette gravité.")
        return
    row = C.pick_row([{"ID": a.id, "Gravité": theme.SEVERITY_LABEL[a.severity], "Catégorie": category(a.kind), "Type": a.kind,
                       "Entrée": a.seq if a.seq >= 0 else None, "Détail": privacy.mask(a.detail)} for a in shown], "an_table")
    ids = [a.id for a in shown]
    focus = st.session_state.pop("focus_anomalies", None)
    if focus in ids:
        st.session_state["an_pick"] = focus
    if row is not None and shown[row].id != st.session_state.get("an_row"):
        st.session_state["an_pick"] = st.session_state["an_row"] = shown[row].id
    if st.session_state.get("an_pick") not in ids:
        st.session_state["an_pick"] = ids[0]
    ident = st.selectbox("Anomalie détaillée", ids, key="an_pick")
    a = next(x for x in shown if x.id == ident)
    entry = next((e for e in audit.entries if e["seq"] == a.seq), None)
    C.badges((theme.SEVERITY_LABEL[a.severity], theme.SEVERITY_COLOR[a.severity]), (category(a.kind), theme.BLUE))
    C.kv([("Description", a.description), ("Preuve", privacy.mask(a.detail)), ("Méthode de détection", method(a.kind, audit.config)),
          ("Recommandation", a.recommendation), ("Entrée du journal", a.seq if a.seq >= 0 else "non localisable"),
          *([("Décision", entry["decision"].get("decision_id")), ("Span ID", entry["span_id"]), ("Hash", entry["hash"])] if entry else [])],
         mono=("Span ID", "Hash"))
    if entry:
        with st.expander("Décision concernée"):
            st.json(privacy.mask_obj(entry["decision"]))


def _series(audit):
    C.section("Valeurs normales et aberrantes")
    frame = shared.decision_frame(audit)
    if frame.empty:
        return
    columns = st.columns(2)
    for column, field, label in zip(columns, ("latency_ms", "confidence"), ("Latence (ms)", "Confiance")):
        values = pd.to_numeric(frame[field], errors="coerce")
        if not values.notna().any():
            continue
        flagged = frame["seq"].isin({a.seq for a in audit.anomalies if a.kind == f"outlier_{field}"})
        fig = go.Figure()
        fig.add_scatter(x=frame["seq"][~flagged], y=values[~flagged], mode="markers", name="Normale", marker=dict(color=theme.BLUE, size=5))
        fig.add_scatter(x=frame["seq"][flagged], y=values[flagged], mode="markers", name="Aberrante",
                        marker=dict(color=theme.RED, size=12, symbol="x"))
        med = values.median()
        half = audit.config["z_thr"] * (values - med).abs().median() / 0.6745
        if half:
            for y in (med - half, med + half):
                fig.add_hline(y=y, line_dash="dot", line_color=theme.ORANGE)
        fig.update_layout(title=f"{label} et seuils (z = {audit.config['z_thr']})", xaxis_title="Entrée")
        with column:
            plot(fig, f"an_{field}")


def _comparison():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "livrables", "evaluation", "isolation_forest.csv")
    if not os.path.exists(path):
        return
    C.section("Comparaison des méthodes : évaluation hors ligne")
    st.caption("Résultats du script scripts/evaluation.py sur des données synthétiques annotées. Ils ne portent pas sur l'audit "
               "actif : Isolation Forest ne fait pas partie du pipeline.")
    with open(path, encoding="utf-8") as f:
        C.table(list(csv.DictReader(f)))


# ----------------------------------------------------------------------------------------------- audit trail
def chain_status(entries: list) -> list:
    """Statut de chaque maillon : 'valide', 'compromis' (premier maillon incohérent) ou 'non fiable' (après)."""
    previous, broken, out = GENESIS, False, []
    for e in entries:
        recomputed = compute_hash(e["prev_hash"], e)
        if broken:
            out.append("non fiable")
        elif e["prev_hash"] != previous or recomputed != e["hash"]:
            out.append("compromis")
            broken = True
        else:
            out.append("valide")
        previous = e["hash"]
    return out


TONE = {"valide": theme.GREEN, "compromis": theme.RED, "non fiable": theme.ORANGE}


def _blocks(entries, statuses, start, stop, missing=0):
    html = []
    for i in range(start, stop):
        e, s = entries[i], statuses[i]
        if html:
            html.append(f'<div class="link" style="--tone:{TONE[s]}"></div>')
        html.append(
            f'<div class="block {"broken" if s == "compromis" else ""}" style="--tone:{TONE[s]}">'
            f'<b>#{e["seq"]} · {escape(privacy.mask(str(e["decision"].get("decision_id"))))}</b>'
            f'<div class="muted">{escape(str(e["decision"].get("timestamp"))[:19])}</div>'
            f'<div class="muted">Previous Hash</div><div class="mono">{escape(e["prev_hash"][:20])}…</div>'
            f'<div class="muted">Current Hash</div><div class="mono">{escape(e["hash"][:20])}…</div>'
            f'{C.badge(s, TONE[s])}</div>')
    if missing and stop == len(entries):
        html.append(f'<div class="link" style="--tone:{theme.RED}"></div><div class="block ghost broken" style="--tone:{theme.RED}">'
                    f'<b>{missing} entrée(s) absente(s)</b><div class="muted">attendues d\'après l\'ancre</div>{C.badge("troncature", theme.RED)}</div>')
    st.html(f'<div class="chain">{"".join(html)}</div>')


def _missing(path: str, count: int) -> int:
    try:
        with open(os.path.splitext(path)[0] + ".anchor.json", encoding="utf-8") as f:
            return max(0, json.load(f)["count"] - count)
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def trail(audit):
    C.hero("Audit Trail", "Chaîne de traçabilité SHA-256 : chaque bloc référence l'empreinte du précédent.")
    original = os.path.join(audit.out, "journal.jsonl")
    box = st.session_state.get("sandbox")
    if box and (box["run_id"] != audit.run_id or not os.path.exists(box["path"])):
        _restore()
        box = None
    path = box["path"] if box else original
    if box:
        st.warning(f"Environnement de démonstration isolé : copie falsifiée ({box['kind']}). Le journal réel n'est pas modifié.",
                   icon=":material/science:")

    if st.button("Verify Journal Integrity", icon=":material/verified:", type="primary", key="tr_verify"):
        result = verify_with_anchor(path)
        (st.success if result["ok"] else st.error)(result["reason"])
    result = verify_with_anchor(path)
    if not result["ok"]:
        C.alerts([("ALERTE CRITIQUE : rupture d'intégrité", result["reason"], theme.RED)], "")
    else:
        C.badges(("Chaîne et ancre valides", theme.GREEN))
    if audit.chain_ok is False and not box:
        st.error(f"Ce journal avait été altéré pendant l'audit : {audit.chain_reason}", icon=":material/gpp_bad:")

    entries = read_journal(path) if os.path.exists(path) else []
    if not entries:
        st.warning("Aucune entrée lisible.")
        return
    statuses = chain_status(entries)
    missing = _missing(path, len(entries))
    broken = next((i for i, s in enumerate(statuses) if s == "compromis"), None)
    focus = broken if broken is not None else (len(entries) - 1 if missing else None)

    with st.container(border=True):
        st.markdown("**Simulation de falsification** (sur une copie temporaire)")
        a, b, c, d = st.columns([2, 1, 1, 1], vertical_alignment="bottom")
        kind = a.selectbox("Attaque", KINDS, key="tr_kind")
        index = b.number_input("Entrée à modifier", 0, max(0, len(entries) - 1), min(50, len(entries) - 1),
                               disabled=kind != "modification", key="tr_index")
        if c.button("Simulate Tampering", icon=":material/bug_report:", width="stretch", key="tr_tamper"):
            _restore()
            folder = tempfile.mkdtemp(prefix="governai_demo_")
            for name in ("journal.jsonl", "journal.anchor.json"):
                if os.path.exists(os.path.join(audit.out, name)):
                    shutil.copy(os.path.join(audit.out, name), folder)
            copy = os.path.join(folder, "journal.jsonl")
            apply_tamper(copy, kind, int(index) if kind == "modification" else None)
            st.session_state["sandbox"] = {"run_id": audit.run_id, "path": copy, "kind": kind}
            st.rerun()
        if d.button("Restaurer", icon=":material/restart_alt:", disabled=not box, width="stretch", key="tr_restore"):
            _restore()
            st.rerun()

    size = 10
    pages = max(1, -(-len(entries) // size))
    anchor_key = (path, focus)
    if st.session_state.get("tr_anchor") != anchor_key:  # se placer sur la rupture quand elle apparaît
        st.session_state["tr_anchor"] = anchor_key
        st.session_state["tr_page"] = (focus // size + 1) if focus is not None else 1
    st.session_state["tr_page"] = min(st.session_state.get("tr_page", 1), pages)
    page = st.number_input(f"Segment de la chaîne (sur {pages})", 1, pages, key="tr_page")
    _blocks(entries, statuses, (page - 1) * size, min(page * size, len(entries)), missing)
    C.section("Registre de la chaîne")
    C.table([{"Entrée": e["seq"], "Decision ID": privacy.mask(str(e["decision"].get("decision_id"))),
              "Timestamp": e["decision"].get("timestamp"), "Previous Hash": e["prev_hash"], "Current Hash": e["hash"],
              "Integrity Status": s} for e, s in zip(entries, statuses)])


def _restore():
    box = st.session_state.pop("sandbox", None)
    if box:
        shutil.rmtree(os.path.dirname(box["path"]), ignore_errors=True)
