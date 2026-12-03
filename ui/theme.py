"""Identité visuelle GovernAI : palette, feuille de style et gabarit Plotly."""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

APP_VERSION = "2.0.0"
BG, SIDEBAR, CARD = "#0B1120", "#0F172A", "#162033"
BLUE, VIOLET, CYAN = "#3B82F6", "#8B5CF6", "#22D3EE"
GREEN, ORANGE, RED = "#10B981", "#F59E0B", "#EF4444"
TEXT, MUTED, BORDER = "#F8FAFC", "#94A3B8", "#25324A"

SEVERITY_COLOR = {"critique": RED, "haute": ORANGE, "moyenne": VIOLET, "faible": BLUE}
SEVERITY_LABEL = {"critique": "Critique", "haute": "Haute", "moyenne": "Moyenne", "faible": "Faible"}
PRIORITY_COLOR = {"P0": RED, "P1": ORANGE, "P2": VIOLET, "P3": BLUE}

CSS = f"""
<style>
:root {{ --bg:{BG}; --card:{CARD}; --border:{BORDER}; --text:{TEXT}; --muted:{MUTED}; }}
.block-container {{ padding-top: 3.2rem; padding-bottom: 3rem; max-width: 1560px; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 8px; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: linear-gradient(90deg, {BLUE}33, {VIOLET}1a); box-shadow: inset 2px 0 0 {BLUE}; }}
[data-testid="stNavSectionHeader"] {{ letter-spacing: .09em; font-size: .68rem; text-transform: uppercase; color: var(--muted); }}
.st-key-topbar {{ border-bottom: 1px solid var(--border); padding-bottom: .6rem; }}
.stButton button, .stDownloadButton button {{ transition: transform .15s ease, box-shadow .15s ease; }}
.stButton button:hover, .stDownloadButton button:hover {{ transform: translateY(-1px); }}
.stButton button[kind="primary"] {{ background: linear-gradient(135deg, {BLUE}, {VIOLET}); border: 0; box-shadow: 0 6px 18px {BLUE}40; }}
[data-testid="stPlotlyChart"] {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; overflow: hidden; }}
[data-testid="stDataFrame"] {{ border: 1px solid var(--border); border-radius: 12px; }}
.mono {{ font-family: 'JetBrains Mono', ui-monospace, monospace; font-size: .8rem; }}
.muted {{ color: var(--muted); }}
@keyframes rise {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}
.hero {{ border: 1px solid var(--border); border-radius: 18px; padding: 22px 26px; animation: rise .35s ease both;
  background: radial-gradient(900px 220px at 0% 0%, {BLUE}2e, transparent 60%), radial-gradient(700px 220px at 100% 0%, {VIOLET}2b, transparent 60%), var(--card); }}
.hero h1 {{ font-size: 1.75rem; font-weight: 800; margin: 0; padding: 0; letter-spacing: -.02em; }}
.hero p {{ color: var(--muted); margin: .35rem 0 .7rem; }}
.section {{ font-size: .78rem; text-transform: uppercase; letter-spacing: .1em; color: var(--muted); margin: 1.1rem 0 .1rem; font-weight: 600; }}
.grid {{ display: grid; gap: 14px; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); }}
.card {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; animation: rise .35s ease both;
  box-shadow: 0 8px 24px #0000002e; color: var(--text); }}
.kpi .head {{ display: flex; align-items: center; gap: 8px; color: var(--muted); font-size: .8rem; font-weight: 600; }}
.kpi .value {{ font-size: 1.9rem; font-weight: 800; letter-spacing: -.02em; margin-top: 4px; line-height: 1.2; }}
.kpi .foot {{ display: flex; justify-content: space-between; align-items: end; gap: 8px; min-height: 28px; font-size: .74rem; color: var(--muted); }}
.badge {{ display: inline-flex; align-items: center; gap: 6px; padding: 2px 10px; border-radius: 99px; font-size: .74rem; font-weight: 600;
  border: 1px solid; white-space: nowrap; margin: 0 4px 4px 0; }}
.badge i {{ width: 6px; height: 6px; border-radius: 99px; background: currentColor; }}
.alert {{ border: 1px solid var(--border); border-left-width: 3px; border-radius: 10px; padding: 9px 12px; background: var(--card); margin-bottom: 8px; color: var(--text); }}
.alert b {{ font-size: .85rem; }} .alert div {{ color: var(--muted); font-size: .8rem; overflow-wrap: anywhere; }}
.kv {{ display: grid; grid-template-columns: minmax(120px, 190px) 1fr; gap: 4px 12px; font-size: .84rem; }}
.kv span:nth-child(odd) {{ color: var(--muted); }} .kv span {{ overflow-wrap: anywhere; }}
.timeline {{ border-left: 2px solid var(--border); margin-left: 6px; padding-left: 18px; }}
.timeline .ev {{ position: relative; margin-bottom: 14px; }}
.timeline .ev::before {{ content: ""; position: absolute; left: -24px; top: 5px; width: 10px; height: 10px; border-radius: 99px; background: var(--dot, {BLUE}); box-shadow: 0 0 0 3px var(--bg); }}
.timeline small {{ color: var(--muted); }}
.chain {{ display: flex; flex-wrap: wrap; align-items: stretch; row-gap: 14px; }}
.block {{ width: 232px; background: var(--card); border: 1px solid var(--border); border-top: 3px solid var(--tone); border-radius: 12px; padding: 10px 12px; color: var(--text); font-size: .8rem; line-height: 1.5; }}
.block.broken {{ box-shadow: 0 0 0 1px {RED}, 0 0 26px {RED}66; animation: pulse 1.4s ease-in-out infinite; }}
.block.ghost {{ border-style: dashed; opacity: .75; }}
.link {{ align-self: center; width: 26px; height: 2px; background: var(--tone); position: relative; }}
.link::after {{ content: ""; position: absolute; right: 0; top: -3px; border-left: 6px solid var(--tone); border-top: 4px solid transparent; border-bottom: 4px solid transparent; }}
@keyframes pulse {{ 50% {{ box-shadow: 0 0 0 1px {RED}, 0 0 6px {RED}33; }} }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; transition: none !important; }} }}
</style>
"""

# Thème « Projection » : contraste renforcé et caractères plus grands pour un vidéoprojecteur.
PROJECTION_CSS = """
<style>
:root { --bg:#000000; --card:#0B1220; --border:#64748B; --text:#FFFFFF; --muted:#CBD5E1; }
html { font-size: 18px; }
.stApp, [data-testid="stSidebar"] { background: #000000 !important; }
</style>
"""

pio.templates["governai"] = go.layout.Template(layout=dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, Segoe UI, sans-serif", color=TEXT, size=13),
    colorway=[BLUE, VIOLET, CYAN, GREEN, ORANGE, RED],
    title=dict(font=dict(size=14), x=0.02, xanchor="left"),
    xaxis=dict(gridcolor="#223049", zerolinecolor="#223049", linecolor=BORDER),
    yaxis=dict(gridcolor="#223049", zerolinecolor="#223049", linecolor=BORDER),
    legend=dict(orientation="h", y=-0.22, x=0), hoverlabel=dict(bgcolor=SIDEBAR, bordercolor=BORDER),
    polar=dict(bgcolor="rgba(0,0,0,0)", radialaxis=dict(gridcolor="#2c3b58"), angularaxis=dict(gridcolor="#2c3b58")),
))


def apply():
    st.html(CSS)
    if st.session_state.get("theme") == "Projection":
        st.html(PROJECTION_CSS)


def plot(fig, key, height=320, **kw):
    fig.update_layout(template="governai", height=height, margin=dict(l=20, r=20, t=48, b=20))
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    return st.plotly_chart(fig, theme=None, width="stretch", key=key, config={"displaylogo": False}, **kw)
