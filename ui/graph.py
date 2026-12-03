"""Graphe interactif de l'architecture : SVG construit ici, clic et rejeu gérés par un composant Streamlit v2."""
from collections import Counter
from html import escape

import streamlit as st

from gov.agents import AGENTS, ORCHESTRATEUR
from ui import theme

STATUS = {"idle": ("Idle", theme.MUTED), "running": ("Running", theme.CYAN), "completed": ("Completed", theme.GREEN),
          "warning": ("Warning", theme.ORANGE), "failed": ("Failed", theme.RED)}

# identifiant -> (nom, rôle, x, y, tracé d'icône)
NODES = {
    "systeme": ("Système IA supervisé", "Émet les décisions", 20, 40, "M5 5h14v14H5zM9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3"),
    "orchestrateur": (ORCHESTRATEUR, "Routage des missions", 430, 40, "M12 3v6M12 9l-7 8M12 9l7 8M3 17h4v4H3zM17 17h4v4h-4zM10 1h4v3h-4z"),
    "journaliseur": (AGENTS["journaliseur"].titre, "Journal chaîné SHA-256", 20, 230, "M6 3h12v18H6zM9 8h6M9 12h6M9 16h3"),
    "verificateur": (AGENTS["verificateur"].titre, "AI Act / NIST AI RMF", 293, 230, "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM9 12l2 2 4-4"),
    "detecteur": (AGENTS["detecteur"].titre, "Anomalies et enquête", 567, 230, "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5"),
    "redacteur": (AGENTS["redacteur"].titre, "Rapport d'audit", 840, 230, "M5 3h10l4 4v14H5zM8 12h8M8 16h8"),
    "journaux": ("Stockage des journaux", "JSONL, ancre, SQLite", 20, 430, "M4 6c0-4 16-4 16 0s-16 4-16 0zM4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0"),
    "otel": ("OpenTelemetry", "Spans exportés", 430, 430, "M3 5h10M7 12h12M11 19h10"),
    "humain": ("Supervision humaine", "Validation des cas", 840, 430, "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM5 20c0-4 3-6 7-6s7 2 7 6"),
}
W, H = 240, 92
TITLE_TO_KEY = {**{a.titre: k for k, a in AGENTS.items()}, ORCHESTRATEUR: "orchestrateur"}


def step_status(step: dict) -> str:
    if step["statut"] != "ok":
        return "failed"
    degraded = step["mode"] == "llm+garde-fou" or step.get("erreur_llm") or any(t.get("bloque") for t in step["tools"])
    return "warning" if degraded else "completed"


def agent_states(steps: list) -> dict:
    """{agent: (statut, durée totale en ms ou None)}."""
    rank = ["idle", "completed", "warning", "failed"]
    out = {k: ("idle", None) for k in AGENTS}
    for s in steps:
        status, total = out[s["agent"]]
        out[s["agent"]] = (max(status, step_status(s), key=rank.index), (total or 0) + s["duree_ms"])
    return out


def _edges(audit) -> list:
    """(source, cible, libellé, couleur, actif) à partir des seuls échanges réellement enregistrés."""
    pairs = Counter((TITLE_TO_KEY.get(m["expediteur"]), TITLE_TO_KEY.get(m["destinataire"])) for m in audit.messages)
    edges = [("systeme", "journaliseur", f"{len(audit.decisions)} décisions", theme.CYAN, bool(audit.decisions))]
    for k in AGENTS:
        n = pairs[("orchestrateur", k)] + pairs[(k, "orchestrateur")]
        edges.append(("orchestrateur", k, f"{n} messages" if n else "", theme.BLUE, bool(n)))
    for (src, dst), n in sorted(pairs.items(), key=str):
        if src in AGENTS and dst in AGENTS:
            edges.append((src, dst, f"{n} transm.", theme.VIOLET, True))
    edges.append(("journaliseur", "journaux", f"{len(audit.entries)} entrées", theme.GREEN, bool(audit.entries)))
    edges.append(("orchestrateur", "otel", f"{len(audit.spans)} spans", theme.MUTED, bool(audit.spans)))
    edges.append(("redacteur", "humain", f"{len(audit.queue)} cas", theme.ORANGE, bool(audit.queue)))
    return edges


def _anchor(src: str, dst: str):
    x1, y1 = NODES[src][2] + W / 2, NODES[src][3] + H / 2
    x2, y2 = NODES[dst][2] + W / 2, NODES[dst][3] + H / 2
    if src == "systeme" or (src, dst) == ("journaliseur", "journaux") or (src, dst) == ("redacteur", "humain"):
        return f"M{x1},{y1 + H / 2} L{x2},{y2 - H / 2}", (x1, (y1 + y2) / 2)
    if src == "orchestrateur" and dst == "otel":
        return f"M{x1},{y1 + H / 2} L{x2},{y2 - H / 2}", (x2, y2 - H / 2 - 20)
    if y1 == y2:  # transmission entre agents : arc sous la rangée, plus profond si l'on saute un agent
        depth = 40 + abs(x2 - x1) / 8 + (14 if x2 < x1 else 0)
        a, b = x1 + (30 if x2 > x1 else -30), x2 - (30 if x2 > x1 else -30)
        y = y1 + H / 2
        return f"M{a},{y} C{a},{y + depth} {b},{y + depth} {b},{y}", ((a + b) / 2, y + depth * .75 + 4)
    mid = (y1 + y2) / 2
    return f"M{x1},{y1 + H / 2} C{x1},{mid} {x2},{mid} {x2},{y2 - H / 2}", (x2, y2 - H / 2 - 12)


def svg(audit) -> str:
    states = agent_states(audit.steps)
    parts = ['<svg viewBox="0 0 1100 540" width="100%" role="img" aria-label="Architecture multi-agents">']
    labels = []
    for src, dst, label, color, active in _edges(audit):
        path, (lx, ly) = _anchor(src, dst)
        parts.append(f'<path class="edge{" on" if active else ""}" data-from="{src}" data-to="{dst}" d="{path}" stroke="{color}"/>')
        if active:
            parts.append(f'<circle r="3.2" fill="{color}"><animateMotion dur="2.6s" repeatCount="indefinite" path="{path}"/></circle>')
        if label:
            labels.append(f'<text class="elabel" x="{lx}" y="{ly}">{escape(label)}</text>')
    for key, (name, role, x, y, glyph) in NODES.items():
        status, ms = states.get(key, (None, None))
        color = STATUS[status][1] if status else theme.BLUE
        foot = f"{STATUS[status][0]}" + (f" · {ms:.0f} ms" if ms is not None else "") if status else ""
        parts.append(
            f'<g class="node" data-id="{key}" data-status="{status or ""}" tabindex="0" role="button" aria-label="{escape(name)}" transform="translate({x},{y})">'
            f'<rect width="{W}" height="{H}" rx="14" stroke="{color}"/>'
            f'<g transform="translate(12,14)" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round"><path d="{glyph}"/></g>'
            f'<text class="name" x="46" y="30">{escape(name)}</text><text class="role" x="46" y="49">{escape(role)}</text>'
            f'<circle class="dot" cx="20" cy="72" r="4" fill="{color}" opacity="{1 if status else 0}"/>'
            f'<text class="state" x="32" y="76" fill="{color}">{escape(foot)}</text></g>')
    return "".join(parts + labels + ["</svg>"])


CSS = f"""
.wrap {{ background: radial-gradient(600px 300px at 50% 0%, {theme.BLUE}1c, transparent), {theme.CARD}; border: 1px solid {theme.BORDER};
  border-radius: 16px; padding: 12px; font-family: Inter, Segoe UI, sans-serif; color: {theme.TEXT}; }}
.bar {{ display: flex; gap: 12px; align-items: center; font-size: 13px; color: {theme.MUTED}; }}
button {{ background: transparent; color: {theme.TEXT}; border: 1px solid {theme.BLUE}; border-radius: 8px; padding: 6px 14px; cursor: pointer; font: inherit; }}
.edge {{ fill: none; stroke-width: 1.4; opacity: .25; }}
.edge.on {{ opacity: .75; stroke-dasharray: 7 7; animation: flow 1.2s linear infinite; }}
.edge.hot {{ stroke-width: 4; opacity: 1; }}
@keyframes flow {{ to {{ stroke-dashoffset: -14; }} }}
.node {{ cursor: pointer; outline: none; }}
.node rect {{ fill: {theme.SIDEBAR}; stroke-width: 1.4; transition: stroke-width .2s, filter .2s; }}
.node:hover rect, .node:focus rect, .node.selected rect {{ stroke-width: 3; filter: drop-shadow(0 0 10px {theme.BLUE}88); }}
.name {{ fill: {theme.TEXT}; font-size: 13.5px; font-weight: 700; }}
.role {{ fill: {theme.MUTED}; font-size: 11.5px; }}
.state {{ font-size: 11.5px; font-weight: 600; }}
.elabel {{ fill: {theme.TEXT}; font-size: 11px; text-anchor: middle; paint-order: stroke; stroke: {theme.CARD}; stroke-width: 4px; }}
"""

JS = """
export default function ({ parentElement, data, setStateValue }) {
  const host = parentElement.querySelector(".stage");
  const button = parentElement.querySelector("button");
  const caption = parentElement.querySelector(".caption");
  host.innerHTML = data.svg;
  const nodes = [...host.querySelectorAll(".node")];
  const select = (node) => setStateValue("selected", node.dataset.id);
  nodes.forEach((node) => {
    node.classList.toggle("selected", node.dataset.id === data.selected);
    node.onclick = () => select(node);
    node.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(node); } };
  });
  let timers = [];
  const stop = () => { timers.forEach(clearTimeout); timers = []; };
  const paint = (key, status) => {
    const node = nodes.find((n) => n.dataset.id === key);
    if (!node) return;
    const [label, color] = data.status[status];
    node.querySelector("rect").setAttribute("stroke", color);
    node.querySelector(".dot").setAttribute("fill", color);
    const text = node.querySelector(".state");
    text.setAttribute("fill", color);
    text.textContent = label;
  };
  button.onclick = () => {
    stop();
    host.innerHTML && Object.keys(data.agents).forEach((k) => paint(k, "idle"));
    data.frames.forEach((frame, i) => timers.push(setTimeout(() => {
      host.querySelectorAll(".edge.hot").forEach((e) => e.classList.remove("hot"));
      host.querySelectorAll(`.edge[data-from="${frame.from}"][data-to="${frame.to}"], .edge[data-from="${frame.to}"][data-to="${frame.from}"]`)
        .forEach((e) => e.classList.add("hot"));
      if (frame.agent) paint(frame.agent, frame.status);
      caption.textContent = `Rejeu ralenti ${i + 1}/${data.frames.length} : ${frame.text}`;
    }, i * 550)));
    timers.push(setTimeout(() => {
      host.querySelectorAll(".edge.hot").forEach((e) => e.classList.remove("hot"));
      caption.textContent = "Rejeu terminé (rythme ralenti ; les durées réelles sont indiquées sur les nœuds).";
    }, data.frames.length * 550));
  };
  return stop;
}
"""

_component = st.components.v2.component(
    "governai_architecture",
    html='<div class="wrap"><div class="bar"><button type="button">Rejouer les échanges</button>'
         '<span class="caption">Cliquez sur un nœud pour consulter son détail.</span></div><div class="stage"></div></div>',
    css=CSS, js=JS)


def frames(audit) -> list:
    """Séquence des messages réellement enregistrés, avec le changement d'état que chacun traduit."""
    final = {s["mission"]: step_status(s) for s in audit.steps}
    out = []
    for m in audit.messages:
        src, dst = TITLE_TO_KEY.get(m["expediteur"]), TITLE_TO_KEY.get(m["destinataire"])
        agent, status = None, None
        if m["type"] == "tache":
            agent, status = dst, "running"
        elif m["type"] == "resultat":
            agent, status = src, final.get(m["mission"], "completed")
        out.append({"from": src, "to": dst, "agent": agent, "status": status,
                    "text": f"{m['expediteur']} -> {m['destinataire']} ({m['type']})"})
    return out


def render(audit, key="architecture"):
    """Affiche le graphe et retourne l'identifiant du nœud cliqué (ou None)."""
    current = st.session_state.get(key)
    selected = current.get("selected") if current else None
    result = _component(key=key, data={"svg": svg(audit), "frames": frames(audit), "status": STATUS, "agents": dict.fromkeys(AGENTS),
                                       "selected": selected}, on_selected_change=lambda: None)
    return result.get("selected") if result else selected
