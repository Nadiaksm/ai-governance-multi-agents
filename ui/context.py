"""Contexte partagé : réglages, audit actif et lancement d'un audit avec progression réelle."""
import os
import time

import streamlit as st

from gov.agents import AGENTS, MISSIONS
from gov.llm import OllamaClient
from gov.state import DEFAULT_CONFIG
from gov.store import Store
from main import run
from ui import components as C
from ui import data, graph

DEFAULTS = {"use_llm": False, "fast": True, "model": "qwen2.5:3b", "host": "http://localhost:11434",
            "admin": "Administrateur", **{k: DEFAULT_CONFIG[k] for k in ("z_thr", "drift_thr", "conf_min")}}


def store() -> Store:
    return Store(os.environ.get("GOV_DATA", "data"))


def settings() -> dict:
    return st.session_state.setdefault("settings", dict(DEFAULTS))


@st.cache_data(ttl=30, show_spinner=False)
def llm_status(model: str, host: str):
    probe = OllamaClient(model, host)
    return probe.ok, probe.status


def audit():
    """Audit actif (le plus récent par défaut), ou None."""
    s = store()
    ids = [r["run_id"] for r in s.runs() if os.path.isdir(r["out_dir"])]
    if not ids:
        return None
    if st.session_state.get("run_id") not in ids:
        st.session_state["run_id"] = ids[0]
    return data.load(s, st.session_state["run_id"])


def _strip(states: dict):
    C.grid([f'<div class="card"><b>{AGENTS[k].titre}</b><br>{C.badge(*graph.STATUS[s])}'
            f'<div class="muted">{detail}</div></div>' for k, (s, detail) in states.items()])


def execute(**kwargs) -> dict:
    """Lance un audit réel en affichant l'état de chaque agent au fil des événements de l'orchestrateur."""
    cfg = settings()
    llm = OllamaClient(cfg["model"], cfg["host"]) if cfg["use_llm"] else None
    states = {k: ("idle", "en attente") for k in AGENTS}
    log = []
    with st.status("Les agents exécutent l'audit…", expanded=True) as box:
        board, journal = st.empty(), st.empty()

        def paint():
            with board.container():
                _strip(states)
            journal.code("\n".join(log[-8:]) or "Initialisation…", language=None)

        def on_event(event):
            mission = MISSIONS[event["mission"]].titre
            if event["type"] == "debut":
                states[event["agent"]] = ("running", mission)
                log.append(f"[début] {AGENTS[event['agent']].titre} : {mission}")
            else:
                rec = event["etape"]
                states[event["agent"]] = (graph.step_status(rec), f"{mission} · {rec['duree_ms']:.0f} ms")
                log.append(f"[{rec['statut']}] {rec['titre']} : {rec['resume'][:140]}")
            paint()

        paint()
        started = time.time()
        result = run(store=store(), llm=llm, llm_scope={"redacteur"} if cfg["fast"] else None,
                     config={k: cfg[k] for k in ("z_thr", "drift_thr", "conf_min")}, on_event=on_event, **kwargs)
        failed = bool(result["errors"])
        box.update(label=f"Audit {result['run_id']} {'incomplet' if failed else 'terminé'} en {time.time() - started:.1f} s",
                   state="error" if failed else "complete", expanded=failed)
    if llm is not None and not llm.ok:
        st.warning(f"{llm.status} : audit exécuté en mode règles.", icon=":material/cloud_off:")
    st.session_state["run_id"] = result["run_id"]
    return result
