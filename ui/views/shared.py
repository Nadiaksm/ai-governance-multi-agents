"""Éléments communs à plusieurs pages."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from gov import privacy
from ui import theme
from ui.theme import plot


def decision_frame(audit) -> pd.DataFrame:
    """Décisions du journal (données personnelles masquées) avec numéro d'entrée et identifiants de trace."""
    rows = [{**privacy.mask_obj(e["decision"]), "seq": e["seq"], "span_id": e["span_id"], "trace_id": e["trace_id"]}
            for e in audit.entries]
    frame = pd.DataFrame(rows)
    for column in ("decision_id", "timestamp", "agent", "model_version", "outcome", "confidence", "latency_ms",
                   "risk_level", "human_review"):
        if column not in frame:
            frame[column] = None
    return frame


def banners(audit):
    if not audit.check["ok"]:
        st.error(f"Altération détectée depuis l'audit : {audit.check['reason']}", icon=":material/gpp_bad:")
    if audit.chain_ok is False:
        st.error(f"Intégrité compromise : {audit.chain_reason}", icon=":material/gpp_bad:")
    for e in audit.meta["errors"]:
        st.error(f"Audit incomplet, échec de l'agent {e['agent']} : {e['erreur']}", icon=":material/error:")
    for b in audit.blocked:
        st.warning(f"Appel bloqué : {b['agent']} a demandé l'outil non autorisé {b['outil']}", icon=":material/block:")
    for note in audit.meta.get("notes", []):
        st.info(note, icon=":material/science:")


def risk_heatmap(audit, key: str, bins: int = 20):
    """Constats (règles et anomalies) par tranche du journal."""
    marks = [(f["rule"], f["seq"]) for f in audit.findings] + [(a.kind, a.seq) for a in audit.anomalies if a.seq >= 0]
    if not marks:
        st.info("Aucun constat à cartographier." if audit.comp and audit.detected else "Contrôles non exécutés.")
        return
    top = max(max(s for _, s in marks) + 1, len(audit.entries), 1)
    size = max(1, -(-top // bins))
    labels = sorted({k for k, _ in marks})
    columns = range(-(-top // size))
    z = [[sum(k == label and s // size == c for k, s in marks) for c in columns] for label in labels]
    fig = go.Figure(go.Heatmap(z=z, x=[f"{c * size}-{min(top, (c + 1) * size) - 1}" for c in columns], y=labels,
                               colorscale=[[0, theme.SIDEBAR], [.3, theme.BLUE], [.65, theme.VIOLET], [1, theme.RED]],
                               xgap=2, ygap=2, hovertemplate="%{y}<br>entrées %{x}<br>%{z} constat(s)<extra></extra>"))
    fig.update_layout(title="Heatmap des risques (constats par tranche du journal)", xaxis_type="category")
    plot(fig, key, 340)
