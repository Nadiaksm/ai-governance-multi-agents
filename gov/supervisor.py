"""Orchestrateur : routage conditionnel des missions, exécuté par un graphe LangGraph (gov/graph.py). Le LLM choisit parmi les missions légalement possibles ;
les garde-fous imposent le minimum (aucune étape obligatoire ne peut être sautée)."""
import json
import os

from gov import behaviour, registry
from gov.agents import MISSIONS, brief, build_agents
from gov.docs import RedacteurDocumentation
from gov.graph import MAX_STEPS, build_graph
from gov.schemas import RouteChoice

OPTIONAL = ("enquete", "recommandations")  # inutiles sans problème détecté


def candidates(st):
    d = st.done
    if "journalisation" not in d:
        return ["journalisation"], "Aucune décision journalisée"
    if not st.logged:  # sans journal, aucun contrôle n'a de sens
        st.skipped = ["conformite", "anomalies", *OPTIONAL]
        if "rapport" not in d:
            return ["rapport"], "Journalisation en échec : audit interrompu"
        return [], "Terminé"
    if "conformite" not in d:
        return ["conformite"], "Vérifier la conformité des décisions journalisées"
    if "anomalies" not in d:
        return ["anomalies"], "Rechercher des anomalies statistiques et d'intégrité"
    if st.has_issues:
        pending = [m for m in OPTIONAL if m not in d]
        if pending:
            return pending, "Problèmes détectés : enquête et correctifs requis"
    elif not st.skipped:
        st.skipped = list(OPTIONAL)
    if "rapport" not in d:
        if st.errors:
            return ["rapport"], "Audit incomplet : documenter les échecs"
        return ["rapport"], ("Aucun problème : enquête et correctifs ignorés" if not st.has_issues else "Documentation finale")
    return [], "Terminé"


class Supervisor:
    def __init__(self, state, llm=None, scope=None, on_event=None):
        """on_event : rappel facultatif (progression affichée par l'interface), sans effet sur l'audit."""
        self.st, self.llm, self.on_event = state, llm, on_event
        self.route_llm = scope is None or "supervisor" in scope
        self.agents = build_agents(state, llm, scope)

    def route(self, cands, why):
        if len(cands) == 1:
            return cands[0], why, "règle"
        if self.route_llm and self.llm is not None and self.llm.ok:
            try:
                prompt = (f"Faits : {brief(self.st)}.\nRaison : {why}.\n"
                          "Choisis la mission à lancer en premier. Réponds en JSON {\"next\": \"...\", \"reason\": \"...\"}.\n"
                          f"Candidats: {', '.join(cands)}")
                m = self.llm.chat([{"role": "system", "content": "Tu es l'orchestrateur d'un système multi-agents de gouvernance IA."},
                                   {"role": "user", "content": prompt}], None, "json")
                choice = RouteChoice.model_validate(json.loads(m.get("content", "{}")))
                if choice.next in cands:
                    return choice.next, (choice.reason or why)[:200], "llm"
            except Exception:
                pass
        return cands[0], why, "règle"

    def emit(self, event: dict):
        if self.on_event is None:
            return
        try:
            self.on_event(event)
        except Exception:  # un affichage défaillant ne doit jamais interrompre un audit
            pass

    def step(self, mission, reason, mode, cands):
        """Exécute une mission et enregistre l'étape."""
        st = self.st
        with st.tracer.start_as_current_span("supervisor.route") as sp:
            sp.set_attribute("route.next", mission)
            sp.set_attribute("route.candidates", ",".join(cands))
            sp.set_attribute("route.reason", reason)
            sp.set_attribute("route.mode", mode)
        agent = MISSIONS[mission].agent
        self.emit({"type": "debut", "agent": agent, "mission": mission})
        rec = self.agents[agent].run(mission, reason)
        st.done.add(mission)
        rec.update({"ordre": len(st.steps) + 1, "routage": mode, "candidats": cands})
        st.steps.append(rec)
        self.emit({"type": "fin", "agent": agent, "mission": mission, "etape": rec, "blocages": len(st.blocked)})
        registry.append(os.path.join(st.out_dir, "agents.jsonl"), "agent", {
            "agent": rec["titre"], "mission": mission, "statut": rec["statut"], "mode": rec["mode"],
            "resume": rec["resume"], "outils": [{"outil": t["outil"], "bloque": bool(t.get("bloque"))} for t in rec["tools"]]})

    def finalize(self):
        # le rapport est écrit pendant l'étape du Rédacteur : on le réécrit pour inclure cette étape
        st = self.st
        st.agent_alerts = behaviour.alerts(st)
        if st.report_path:
            try:
                RedacteurDocumentation(st.tracer).write(st.out_dir, st)
            except Exception as e:
                st.errors.append({"agent": "Rédacteur-Documentation", "mission": "rapport", "erreur": f"{type(e).__name__}: {e}"})

    def run(self, pause_humaine=False):
        """Exécute le graphe. Avec pause_humaine, s'arrête avant la validation humaine s'il y a des cas à examiner."""
        self.graph = build_graph(self, candidates, pause_humaine)
        self.config = {"configurable": {"thread_id": "audit"}, "recursion_limit": MAX_STEPS}
        self.graph.invoke({}, self.config)
        return self.st

    @property
    def paused(self) -> bool:
        return "validation_humaine" in self.graph.get_state(self.config).next

    def resume(self, validations=()):
        """Reprend après l'interruption, en transmettant les décisions de l'humain à l'état du graphe."""
        if not self.paused:
            raise RuntimeError("aucune validation humaine en attente")
        self.graph.update_state(self.config, {"validations": list(validations)})
        self.graph.invoke(None, self.config)
        return self.st
