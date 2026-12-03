"""Cadre de l'application : barre latérale, barre supérieure et lancement d'audit."""
import streamlit as st

from gov import privacy
from gov.loader import load_decisions
from gov.scenarios import SCENARIOS
from gov.store import PENDING
from gov.tamper import KINDS
from ui import components as C
from ui import context, theme


def sidebar(audit):
    cfg = context.settings()
    s = context.store()
    registry_state = s.verify_registry()
    items = [("Registre intègre", theme.GREEN) if registry_state["ok"] else ("Registre altéré", theme.RED)]
    if audit is not None:
        ok = audit.check["ok"] and audit.chain_ok and not audit.meta["errors"]
        items.append(("Audit sain", theme.GREEN) if ok else ("Audit à examiner", theme.ORANGE))
    if not cfg["use_llm"]:
        items.append(("LLM désactivé : mode règles", theme.MUTED))
    else:
        ok, status = context.llm_status(cfg["model"], cfg["host"])
        items.append((f"LLM connecté : {cfg['model']}", theme.GREEN) if ok else ("LLM injoignable", theme.RED))
    with st.sidebar:
        C.section("Statut du système")
        C.badges(*items)
        st.caption(f"GovernAI v{theme.APP_VERSION}  \nTrace every decision. Govern every action. Trust your AI.  \n"
                   "**Majda Chouiekh & Nadia El Kasmi**")


def _notifications(audit) -> list:
    if audit is None:
        return []
    out = []
    if not audit.check["ok"]:
        out.append(("Altération détectée", audit.check["reason"], theme.RED))
    if audit.chain_ok is False:
        out.append(("Intégrité du journal compromise", audit.chain_reason, theme.RED))
    out += [(f"Échec de {e['agent']}", e["erreur"], theme.RED) for e in audit.meta["errors"]]
    out += [(f"Outil bloqué : {b['outil']}", b["agent"], theme.ORANGE) for b in audit.blocked]
    out += [(x["id"], x["description"], theme.ORANGE) for x in audit.agent_alerts]
    pending = sum(q["statut"] == PENDING for q in audit.queue)
    if pending:
        out.append(("Revue humaine en attente", f"{pending} élément(s)", theme.ORANGE))
    critical = [a for a in audit.anomalies if a.severity == "critique"]
    out += [(f"{a.id} · {a.kind}", a.detail, theme.RED) for a in critical]
    return out


def topbar(audit, pages: dict):
    target = st.session_state.pop("goto", None)
    if target:
        st.switch_page(pages[target])
    s = context.store()
    cfg = context.settings()
    with st.container(key="topbar"):
        search, picker, launch, notif, look, profile = st.columns([2.6, 2.6, 3.2, 1.1, 0.9, 0.9], vertical_alignment="bottom")
        query = search.text_input("Recherche globale", placeholder="Décision, span, anomalie, page…",
                                  label_visibility="collapsed", icon=":material/search:", key="search")
        runs = s.runs()
        if runs:
            labels = {r["run_id"]: f"{r['created_at'][:16].replace('T', ' ')} · {r['scenario']}" for r in runs}
            if st.session_state.get("run_id") in labels:
                st.session_state["picker"] = st.session_state["run_id"]
            picker.selectbox("Audit actif", list(labels), format_func=labels.get, key="picker", label_visibility="collapsed",
                             help="Audit affiché par toutes les pages",
                             on_change=lambda: st.session_state.update(run_id=st.session_state["picker"]))
        with launch.popover("Launch Governance Audit", icon=":material/play_arrow:", type="primary", width="stretch"):
            _launch_form()
        notes = _notifications(audit)
        with notif.popover(str(len(notes)), icon=":material/notifications:", help="Notifications de l'audit actif", width="stretch"):
            C.alerts(notes[:12], "Aucune notification.")
        with look.popover("", icon=":material/contrast:", help="Thème d'affichage", width="stretch"):
            st.radio("Thème", ["Dark", "Projection"], key="theme_choice",
                     on_change=lambda: st.session_state.update(theme=st.session_state["theme_choice"]),
                     captions=["Sombre, usage courant", "Contraste élevé et texte agrandi"])
        with profile.popover("", icon=":material/account_circle:", help="Profil", width="stretch"):
            st.markdown(f"**{privacy.mask(cfg['admin'])}**")
            st.caption("Profil local sans authentification. Le nom sert d'auteur par défaut des interventions "
                       "(modifiable dans System Settings).")
    if query and audit is not None:
        _search_results(audit, query.strip().lower(), pages)


def _search_results(audit, q: str, pages: dict):
    hits = [("page", key, f"Page : {page.title}") for key, page in pages.items() if q in page.title.lower()]
    for e in audit.entries:
        d = e["decision"]
        if q in f"{d.get('decision_id')} {e['span_id']} {e['hash']} {d.get('model_version')}".lower():
            hits.append(("decisions", e["span_id"], f"Décision {d.get('decision_id')} (entrée {e['seq']})"))
    hits += [("anomalies", a.id, f"Anomalie {a.id} : {a.kind}") for a in audit.anomalies
             if q in f"{a.id} {a.kind} {a.detail}".lower()]
    with st.container(border=True):
        st.caption(f"{len(hits)} résultat(s) dans l'audit actif" + (" (6 premiers)" if len(hits) > 6 else ""))
        for i, (kind, ident, label) in enumerate(hits[:6]):
            st.button(privacy.mask(label), key=f"hit{i}", type="tertiary", icon=":material/arrow_forward:",
                      on_click=_open_hit, args=(kind, ident))


def _open_hit(kind: str, ident: str):
    """Vide la recherche et mémorise la destination (la navigation se fait hors du rappel)."""
    st.session_state["search"] = ""
    if kind != "page":
        st.session_state[f"focus_{kind}"] = ident
    st.session_state["goto"] = ident if kind == "page" else kind


def _launch_form():
    up = st.file_uploader("Importer CSV / JSON / JSONL", type=["csv", "json", "jsonl"], key="upload")
    scen = st.selectbox("Scénario de démonstration", list(SCENARIOS), format_func=lambda k: SCENARIOS[k]["label"],
                        disabled=up is not None, key="scenario")
    if up is None:
        st.caption(SCENARIOS[scen]["desc"])
    n = st.slider("Nombre de décisions simulées", 50, 1000, 200, step=50, disabled=up is not None, key="n")
    seed = st.number_input("Graine aléatoire", value=42, step=1, disabled=up is not None, key="seed")
    tamper = st.selectbox("Attaque simulée sur le journal", ["(selon scénario)", "aucune"] + KINDS, key="tamper")
    st.caption("Seuils et modèle de langage : page System Settings.")
    if st.button("Lancer l'audit", type="primary", icon=":material/play_arrow:", width="stretch", key="run_audit"):
        st.session_state["pending"] = dict(upload=(up.getvalue(), up.name) if up else None, scenario=scen, n=n,
                                           seed=int(seed), tamper=None if tamper == "(selon scénario)" else tamper)
        st.rerun()  # l'audit s'exécute dans la zone principale, au prochain passage du script


def launch_default():
    """Lance le scénario choisi dans le menu de la barre supérieure (scénario complet par défaut)."""
    chosen = st.session_state.get("tamper", "(selon scénario)")
    st.session_state["pending"] = dict(
        upload=None, scenario=st.session_state.get("scenario", "incident_complet"), n=st.session_state.get("n", 200),
        seed=int(st.session_state.get("seed", 42)), tamper=None if chosen == "(selon scénario)" else chosen)


def run_pending():
    """Exécute dans la zone principale l'audit demandé depuis la barre supérieure."""
    job = st.session_state.pop("pending", None)
    if job is None:
        return False
    try:
        upload = job.pop("upload")
        decisions, warnings = load_decisions(*upload) if upload else (None, [])
        for w in warnings:
            st.warning(w, icon=":material/warning:")
        context.execute(decisions=decisions, **job)
    except Exception as e:
        st.error(f"L'audit n'a pas pu être exécuté : {type(e).__name__}: {e}", icon=":material/error:")
        return False
    return True
