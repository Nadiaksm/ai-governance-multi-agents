"""Les 4 agents et leurs missions : boucle LLM avec outils + garde-fous déterministes + mode règles sans LLM.

Un agent porte un rôle, un objectif, des instructions et des outils. Une mission est une étape confiée à un agent ;
seuls les outils de la mission en cours sont autorisés (moindre privilège)."""
import json
import time
from collections import Counter
from dataclasses import dataclass

from opentelemetry.trace import Status, StatusCode
from pydantic import ValidationError

from gov.schemas import Message
from gov.tools import build_tools

ORCHESTRATEUR = "Orchestrateur"


@dataclass(frozen=True)
class AgentSpec:
    titre: str
    role: str
    objectif: str
    instructions: str


@dataclass(frozen=True)
class Mission:
    titre: str
    agent: str
    instructions: str
    outils: tuple
    contexte: str       # données de l'état partagé que l'agent consulte
    destinataires: tuple  # agents à qui le résultat est transmis


AGENTS = {
    "journaliseur": AgentSpec(
        "Journaliseur", "Greffier du journal d'audit",
        "Enregistrer chaque décision de façon infalsifiable et prouver que le journal est intègre.",
        "Tu ne modifies jamais une décision : tu l'enregistres telle que reçue."),
    "verificateur": AgentSpec(
        "Vérificateur-Conformité", "Contrôleur de conformité (AI Act, NIST AI RMF)",
        "Identifier les non-conformités puis proposer les actions correctives.",
        "Tu t'appuies uniquement sur les résultats de tes outils ; tu n'inventes ni règle ni référence."),
    "detecteur": AgentSpec(
        "Détecteur-Anomalies", "Analyste des comportements anormaux",
        "Repérer les anomalies et en rechercher les causes probables sur les cas les plus graves.",
        "Tu distingues les faits (outils) de tes hypothèses sur les causes."),
    "redacteur": AgentSpec(
        "Rédacteur-Documentation", "Rédacteur du rapport d'audit",
        "Produire un rapport fidèle aux résultats, y compris les échecs.",
        "Tu n'inventes aucun chiffre."),
}

MISSIONS = {
    "journalisation": Mission(
        "Journalisation", "journaliseur",
        "Journalise les décisions puis vérifie l'intégrité du journal, en appelant tes outils dans cet ordre.",
        ("journaliser_decisions", "verifier_chaine"), "décisions reçues", ("verificateur", "detecteur")),
    "conformite": Mission(
        "Contrôle de conformité", "verificateur",
        "Appelle ton outil puis résume en deux phrases les non-conformités principales.",
        ("verifier_conformite",), "entrées du journal", ("detecteur",)),
    "anomalies": Mission(
        "Détection d'anomalies", "detecteur",
        "Appelle ton outil puis résume en deux phrases les anomalies.",
        ("detecter_anomalies",), "entrées du journal, résultat de l'intégrité", ("verificateur",)),
    "enquete": Mission(
        "Enquête sur les cas graves", "detecteur",
        "Appelle lister_cas_prioritaires, puis inspecter_decision (avec un decision_id ou span_id) pour les 2 ou 3 "
        "cas les plus graves. Conclus en deux phrases sur les causes probables.",
        ("lister_cas_prioritaires", "inspecter_decision"), "non-conformités, anomalies, traces", ("redacteur",)),
    "recommandations": Mission(
        "Recommandations correctives", "verificateur",
        "Appelle generer_recommandations puis indique en deux phrases les actions les plus urgentes.",
        ("generer_recommandations",), "non-conformités et anomalies détectées", ("redacteur",)),
    "rapport": Mission(
        "Rapport d'audit", "redacteur",
        "Rédige un résumé exécutif factuel de 4 à 6 phrases à partir des faits fournis, "
        "puis appelle rediger_rapport avec ce résumé dans resume_executif.",
        ("rediger_rapport",), "tous les résultats, les erreurs et les appels bloqués", ()),
}


def agent_card(key: str) -> dict:
    """Description explicite d'un agent (interface et rapport)."""
    s = AGENTS[key]
    missions = [m for m in MISSIONS.values() if m.agent == key]
    return {"titre": s.titre, "role": s.role, "objectif": s.objectif, "instructions": s.instructions,
            "outils": [t for m in missions for t in m.outils],
            "contexte": [m.contexte for m in missions], "missions": [m.titre for m in missions]}


def brief(st) -> str:
    n = len(st.entries) or len(st.decisions)
    parts = [f"{n} décisions"]
    if st.chain:
        parts.append(f"intégrité du journal : {st.chain['reason']}")
    if st.comp:
        c = Counter(f["rule"] for f in st.comp["findings"])
        parts.append(f"{len(st.comp['findings'])} non-conformités {dict(c)}")
    if st.detected:
        c = Counter(a.kind for a in st.anomalies)
        parts.append(f"{len(st.anomalies)} anomalies {dict(c)}")
    if st.recos:
        c = Counter(r["priorite"] for r in st.recos)
        parts.append(f"recommandations {dict(c)}")
    if st.inspections:
        parts.append("inspectées : " + ", ".join(i["decision_id"] for i in st.inspections))
    return " ; ".join(parts)


def send(st, expediteur, destinataire, kind, mission, contenu):
    """Enregistre un message validé entre l'orchestrateur et les agents."""
    msg = Message(ordre=len(st.messages) + 1, expediteur=expediteur, destinataire=destinataire,
                  type=kind, mission=mission, contenu=contenu).model_dump()
    st.messages.append(msg)
    with st.tracer.start_as_current_span("agent.message") as sp:
        sp.set_attribute("message.from", expediteur)
        sp.set_attribute("message.to", destinataire)
        sp.set_attribute("message.type", kind)
    return msg


def _fb_journalisation(a):
    if not a.st.logged:
        a.call("journaliser_decisions", {})
    # un journal partiellement écrit ne doit pas être déclaré valide
    if a.st.logged and not a.st.verified:
        a.call("verifier_chaine", {})


def _fb_enquete(a):
    res = a.call("lister_cas_prioritaires", {"max_cas": 3})
    if "erreur" in res:
        return
    failed = False
    for c in res.get("cas", [])[:3]:
        failed |= "erreur" in a.call("inspecter_decision", {"identifiant": c["span_id"] or c["decision_id"]})
    if not failed:
        a.st.investigated = True


class Agent:
    def __init__(self, key, state, llm, tools):
        self.key, self.st, self.llm = key, state, llm
        self.spec = AGENTS[key]
        self.titre = self.spec.titre
        self.all_tools = {t.name: t for t in tools}
        self.tools = self.all_tools
        self.mission = None
        self.record = None

    # --- exécution d'un outil (avec span) ---
    def call(self, name, args):
        tool = self.tools.get(name)
        if tool is None:
            return self._block(str(name), args)
        args = {k: v for k, v in (args or {}).items() if k in tool.properties}
        with self.st.tracer.start_as_current_span(f"tool.{name}") as sp:
            sp.set_attribute("tool.args", json.dumps(args, ensure_ascii=False, default=str))
            try:
                res = tool.fn(**args)
                if "erreur" not in res and tool.output is not None:
                    tool.output.model_validate(res)
            except Exception as e:
                res = {"erreur": f"{type(e).__name__}: {e}"}
                sp.record_exception(e)
                sp.set_status(Status(StatusCode.ERROR, res["erreur"]))
            sp.set_attribute("tool.ok", "erreur" not in res)
        if self.record is not None:
            self.record["tools"].append({"outil": name, "args": args, "resultat": res})
        return res

    def _block(self, name, args):
        """Refuse un outil hors de la mission de l'agent et garde une trace du refus."""
        res = {"erreur": f"outil non autorisé pour l'agent {self.titre} : {name[:80]}"}
        with self.st.tracer.start_as_current_span("tool.blocked") as sp:
            sp.set_attribute("tool.name", name[:80])
            sp.set_attribute("tool.args", json.dumps(args, ensure_ascii=False, default=str)[:500])
            sp.set_attribute("tool.authorized", False)
            sp.set_attribute("agent.name", self.key)
            sp.set_status(Status(StatusCode.ERROR, res["erreur"]))
        self.st.blocked.append({"agent": self.titre, "outil": name[:80]})
        if self.record is not None:
            self.record["tools"].append({"outil": name[:80], "args": args, "resultat": res, "bloque": True})
        return res

    # --- garde-fous : état attendu ---
    def is_done(self):
        s = self.st
        return {"journalisation": s.logged and s.verified, "conformite": s.comp is not None,
                "anomalies": s.detected, "enquete": s.investigated,
                "recommandations": s.remediated, "rapport": s.report_path is not None}[self.mission]

    def ensure(self):
        if self.mission == "journalisation":
            _fb_journalisation(self)
        elif self.mission == "enquete":
            _fb_enquete(self)
        else:
            self.call(MISSIONS[self.mission].outils[0], {})

    def summarize(self):
        s, m = self.st, self.mission
        if m == "journalisation":
            extra = f" {len(s.schema_issues)} écarts de schéma." if s.schema_issues else ""
            return f"{len(s.entries)} entrées dans le journal. Intégrité : {s.chain.get('reason')}.{extra}"
        if m == "conformite":
            return f"{len(s.comp['findings'])} non-conformités sur {len(s.entries)} décisions."
        if m == "anomalies":
            c = Counter(a.kind for a in s.anomalies)
            return f"{len(s.anomalies)} anomalies" + (" : " + ", ".join(f"{a} x{b}" for a, b in c.items()) if c else ".")
        if m == "enquete":
            return f"{len(s.inspections)} décisions inspectées : " + ", ".join(i["decision_id"] for i in s.inspections)
        if m == "recommandations":
            c = Counter(r["priorite"] for r in s.recos)
            return f"{len(s.recos)} recommandations " + str(dict(sorted(c.items())))
        return f"Rapport rédigé ({s.report_path})."

    def system_prompt(self):
        s, m = self.spec, MISSIONS[self.mission]
        return (f"Tu es l'agent {s.titre} d'un système de gouvernance IA. Rôle : {s.role}. Objectif : {s.objectif} "
                f"{s.instructions} Mission : {m.instructions} Réponds en français.")

    def task(self):
        return f"Faits actuels : {brief(self.st)}.\nExécute ta mission avec tes outils."

    # --- boucle LLM ---
    def _llm_loop(self):
        msgs = [{"role": "system", "content": self.system_prompt()}, {"role": "user", "content": self.task()}]
        schemas = [t.schema() for t in self.tools.values()]
        for _ in range(6):
            m = self.llm.chat(msgs, schemas)
            calls = m.get("tool_calls") or []
            msgs.append({"role": "assistant", "content": m.get("content", "") or "", "tool_calls": calls})
            if not calls:
                return (m.get("content") or "").strip()
            for c in calls:
                fn = c.get("function", {})
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                res = self.call(fn.get("name", ""), args)
                msgs.append({"role": "tool", "tool_name": fn.get("name", ""),
                             "content": json.dumps(res, ensure_ascii=False, default=str)[:3000]})
        return ""

    def run(self, mission, reason):
        t0 = time.time()
        spec = MISSIONS[mission]
        self.mission = mission
        self.tools = {n: self.all_tools[n] for n in spec.outils}
        self.record = {"agent": self.key, "titre": self.titre, "mission": mission, "mission_titre": spec.titre,
                       "mode": "règles", "tools": [], "raison": reason}
        text = ""
        with self.st.tracer.start_as_current_span(f"agent.{self.key}") as sp:
            sp.set_attribute("agent.reason", reason)
            sp.set_attribute("agent.mission", mission)
            try:
                send(self.st, ORCHESTRATEUR, self.titre, "tache", mission,
                     {"raison": reason, "contexte": brief(self.st), "outils": list(spec.outils)})
            except ValidationError as e:
                sp.record_exception(e)
            if self.llm is not None and self.llm.ok:
                try:
                    text = self._llm_loop()
                    self.record["mode"] = "llm"
                except Exception as e:
                    self.record["mode"] = "règles"
                    self.record["erreur_llm"] = f"{type(e).__name__}: {str(e)[:150]}"
            cause = None
            if not self.is_done():
                try:
                    self.ensure()
                except Exception as e:
                    cause = f"{type(e).__name__}: {e}"
                    sp.record_exception(e)
                if self.record["mode"] == "llm":
                    self.record["mode"] = "llm+garde-fou"
            sp.set_attribute("agent.mode", self.record["mode"])
            if self.is_done():
                self.record["statut"] = "ok"
                self.record["resume"] = text or self.summarize()
            else:  # échec : on l'enregistre et l'orchestrateur poursuit en mode dégradé
                tool_errors = [t["resultat"]["erreur"] for t in self.record["tools"]
                               if "erreur" in t["resultat"] and not t.get("bloque")]
                cause = cause or (tool_errors[-1] if tool_errors else "mission non accomplie")
                self.record.update(statut="erreur", erreur=cause, resume=f"Échec : {cause}")
                self.st.errors.append({"agent": self.titre, "mission": mission, "erreur": cause})
                sp.set_status(Status(StatusCode.ERROR, cause))
            self._publish()
        self.record["duree_ms"] = round((time.time() - t0) * 1000, 1)
        return self.record

    def _publish(self):
        """Compte rendu à l'orchestrateur et transmission aux agents qui consomment le résultat."""
        spec, rec = MISSIONS[self.mission], self.record
        send(self.st, self.titre, ORCHESTRATEUR, "resultat", self.mission,
             {"statut": rec["statut"], "resume": rec["resume"][:600]})
        if rec["statut"] != "ok":
            return
        outputs = {t["outil"]: {k: v for k, v in t["resultat"].items() if k not in ("exemples", "decision")}
                   for t in rec["tools"] if "erreur" not in t["resultat"]}
        for dest in spec.destinataires:
            send(self.st, self.titre, AGENTS[dest].titre, "transmission", self.mission, outputs)


def build_agents(state, llm=None, scope=None):
    """scope : ensemble d'agents autorisés à utiliser le LLM (None = tous)."""
    tools = build_tools(state)
    return {k: Agent(k, state, llm if (scope is None or k in scope) else None, tools[k]) for k in AGENTS}
