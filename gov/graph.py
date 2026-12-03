"""Orchestration LangGraph.

  START -> orchestrateur -> <mission> -> orchestrateur -> ... -> finalisation -> [validation_humaine] -> END

L'orchestrateur applique `candidates()` (dépendances entre missions) ; chaque mission est un nœud.
L'état du graphe porte la mémoire de l'audit sous forme sérialisable (missions faites, erreurs, étapes,
file de revue) ; les objets non sérialisables (traceur, données de travail) restent dans `State`."""
from typing import Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from gov.agents import MISSIONS

MAX_STEPS = 40  # borne de sécurité contre une boucle de routage


class AuditState(TypedDict, total=False):
    suivante: Optional[str]
    raison: str
    routage: str
    candidats: list
    faites: list
    ignorees: list
    erreurs: list
    etapes: list
    revue: list
    validations: list  # renseigné par l'humain pendant l'interruption


def build_graph(supervisor, candidates, pause_humaine=False):
    st = supervisor.st

    def memory():
        return {"faites": sorted(st.done), "ignorees": list(st.skipped), "erreurs": list(st.errors),
                "etapes": [{k: s[k] for k in ("ordre", "agent", "mission", "statut", "resume")} for s in st.steps]}

    def orchestrateur(_state):
        cands, why = candidates(st)
        if not cands:
            return {"suivante": None, **memory()}
        nxt, reason, mode = supervisor.route(cands, why)
        return {"suivante": nxt, "raison": reason, "routage": mode, "candidats": cands, **memory()}

    def mission_node(name):
        def node(state):
            supervisor.step(name, state["raison"], state["routage"], state["candidats"])
            return memory()
        return node

    def finalisation(_state):
        supervisor.finalize()
        return {"revue": list(st.review), **memory()}

    def validation_humaine(state):
        for v in state.get("validations") or []:
            st.notes.append(f"Validation humaine pendant l'audit : {v}")
        supervisor.finalize()
        return memory()

    g = StateGraph(AuditState)
    g.add_node("orchestrateur", orchestrateur)
    for name in MISSIONS:
        g.add_node(name, mission_node(name))
        g.add_edge(name, "orchestrateur")
    g.add_node("finalisation", finalisation)
    g.add_node("validation_humaine", validation_humaine)
    g.add_edge(START, "orchestrateur")
    g.add_conditional_edges("orchestrateur", lambda s: s["suivante"] or "finalisation", [*MISSIONS, "finalisation"])
    g.add_conditional_edges("finalisation", lambda s: "validation_humaine" if s.get("revue") else END,
                            ["validation_humaine", END])
    g.add_edge("validation_humaine", END)
    return g.compile(checkpointer=MemorySaver(), interrupt_before=["validation_humaine"] if pause_humaine else [])
