"""Composants HTML réutilisables. Tout texte issu des données est échappé."""
from base64 import b64encode
from html import escape

import pandas as pd
import streamlit as st

from ui import theme

ICONS = {  # tracés SVG (grille 24 x 24)
    "decisions": "M4 6h16M4 12h16M4 18h10",
    "shield": "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM9 12l2 2 4-4",
    "alert": "M12 3 2 20h20zM12 10v4M12 17v.5",
    "flame": "M12 3c1 5 6 6 6 11a6 6 0 0 1-12 0c0-3 2-4 3-6 1 2 3 1 3-5z",
    "trace": "M3 5h10M7 12h12M11 19h10",
    "lock": "M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3",
    "clock": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
    "user": "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM5 20c0-4 3-6 7-6s7 2 7 6",
}


def _img(svg: str, width: int, height: int, alt: str = "") -> str:
    """Streamlit retire les balises <svg> du HTML : on les transmet comme images."""
    return (f'<img width="{width}" height="{height}" alt="{escape(alt)}" '
            f'src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">')


def icon(name: str, color: str = theme.CYAN, size: int = 18) -> str:
    return _img(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
                f'stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[name]}"/></svg>', size, size)


def sparkline(values: list, color: str) -> str:
    points = [v for v in values if v is not None]
    if len(points) < 2:
        return ""
    lo, hi = min(points), max(points)
    span = (hi - lo) or 1
    xy = " ".join(f"{i * 80 / (len(points) - 1):.1f},{24 - (v - lo) / span * 20:.1f}" for i, v in enumerate(points))
    return _img(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 82 28"><polyline points="{xy}" fill="none" '
                f'stroke="{color}" stroke-width="1.8"/></svg>', 82, 28, f"évolution sur {len(points)} audits")


def kpi(label, value, ico, color=theme.CYAN, note="", spark="", tip="") -> str:
    return (f'<div class="card kpi" title="{escape(tip)}"><div class="head">{icon(ico, color)}{escape(label)}</div>'
            f'<div class="value">{escape(str(value))}</div><div class="foot"><span>{note}</span>{spark}</div></div>')


def grid(cards: list):
    width = 230 if len(cards) % 4 == 0 else 180  # 8 cartes sur 4 colonnes, 5 cartes sur une ligne
    st.html(f'<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax({width}px,1fr))">{"".join(cards)}</div>')


def badge(text, color) -> str:
    return f'<span class="badge" style="color:{color};border-color:{color}66;background:{color}1f"><i></i>{escape(str(text))}</span>'


def badges(*items):
    st.html("".join(badge(t, c) for t, c in items))


def hero(title, subtitle, items=()):
    st.html(f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p>'
            f'{"".join(badge(t, c) for t, c in items)}</div>')


def section(title):
    st.html(f'<div class="section">{escape(title)}</div>')


def alert(title, detail, color) -> str:
    return (f'<div class="alert" style="border-left-color:{color}"><b>{escape(str(title))}</b>'
            f'<div>{escape(str(detail))}</div></div>')


def alerts(items: list, empty: str):
    st.html("".join(alert(*i) for i in items) if items else f'<div class="card muted">{escape(empty)}</div>')


def kv(pairs, mono=()):
    cells = "".join(f'<span>{escape(str(k))}</span><span class="{"mono" if k in mono else ""}">{escape(str(v))}</span>'
                    for k, v in pairs)
    st.html(f'<div class="card kv">{cells}</div>')


def timeline(events: list):
    """events : [(titre, détail, couleur)]."""
    st.html('<div class="timeline">' + "".join(
        f'<div class="ev" style="--dot:{c}"><b>{escape(str(t))}</b><br><small>{escape(str(d))}</small></div>'
        for t, d, c in events) + "</div>")


def table(rows: list, empty: str = None, **kw):
    if not rows:
        if empty:
            st.info(empty, icon=":material/info:")
        return None
    return st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, **kw)


def pick_row(rows: list, key: str, **kw):
    """Tableau à sélection d'une ligne ; retourne l'indice choisi ou None."""
    event = st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, on_select="rerun",
                         selection_mode="single-row", key=key, **kw)
    chosen = event.selection.rows if event else []
    return chosen[0] if chosen and chosen[0] < len(rows) else None


def percent(value) -> str:
    return "—" if value is None else f"{value:.1%}"
