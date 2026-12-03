"""Vue d'un audit enregistré, seule source de données des pages (SQLite, journal, traces).

Rien n'est inventé : un contrôle non exécuté vaut None, jamais 0."""
import json
import os
from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from types import SimpleNamespace

import streamlit as st

from gov.anomaly import Anomaly
from gov.compliance import build_rules
from gov.journal import read_journal, verify_with_anchor
from gov.scenarios import SCENARIOS
from gov.state import DEFAULT_CONFIG
from gov.store import PENDING, Store


def read_spans(out: str) -> list:
    """Spans OpenTelemetry exportés, enrichis de la profondeur, de la durée et de l'agent englobant."""
    path = os.path.join(out, "traces.jsonl")
    if not os.path.exists(path):
        return []
    spans = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                spans.append(json.loads(line))
            except ValueError:
                continue
    by_id = {s["span_id"]: s for s in spans}
    for s in spans:
        s["duration_ms"] = (s["end_ns"] - s["start_ns"]) / 1e6
        node, depth, agent = s, 0, None
        while node is not None:
            name = node["name"]
            if agent is None and name.startswith("agent.") and name != "agent.message":
                agent = name[6:]
            node = by_id.get(node["parent_id"])
            depth += node is not None
        s["depth"], s["agent"] = depth, agent or "orchestrateur"
    return sorted(spans, key=lambda s: s["start_ns"])


@dataclass
class Audit:
    run_id: str
    created_at: str
    scenario: str
    out: str
    meta: dict
    entries: list
    decisions: list
    findings: list
    anomalies: list
    recos: list
    steps: list
    queue: list
    interventions: list
    agent_alerts: list
    messages: list
    blocked: list
    spans: list
    check: dict

    @property
    def config(self) -> dict:
        return {**DEFAULT_CONFIG, **self.meta.get("config", {})}

    @property
    def detected(self) -> bool:
        return self.meta["anomalies"] is not None

    @property
    def chain_ok(self):
        return self.meta["chain_ok"]

    @cached_property
    def journal_now(self) -> dict:
        return verify_with_anchor(os.path.join(self.out, "journal.jsonl"))

    @property
    def chain_reason(self):
        return self.meta.get("chain_reason") or (self.journal_now["reason"] if self.chain_ok is not None else None)

    @property
    def source_label(self) -> str:
        if self.scenario == "import":
            return "Données importées par l'utilisateur"
        if self.scenario == "simulation":
            return "Données simulées (Audit Simulation Lab)"
        return f"Données simulées : {SCENARIOS.get(self.scenario, {}).get('label', self.scenario)}"

    @cached_property
    def comp(self):
        """Statistiques par règle, ou None si le contrôle n'a pas été exécuté."""
        if self.meta["violations"] is None:
            return None
        rules = build_rules(self.config["conf_min"])
        fails = Counter(f["rule"] for f in self.findings)
        n = len(self.entries)
        return {"rules": rules, "findings": self.findings,
                "stats": {r.id: {"fail": fails[r.id], "pass": max(0, n - fails[r.id])} for r in rules}}

    @cached_property
    def bad_seqs(self) -> set:
        return {f["seq"] for f in self.findings}

    @cached_property
    def span_ids(self) -> dict:
        return {s["span_id"]: s for s in self.spans}

    def metrics(self) -> dict:
        n = len(self.entries)
        decision_spans = {s["span_id"] for s in self.spans if s["name"] == "algorithmic_decision"}
        durations = [s["duree_ms"] for s in self.steps]
        return {
            "total": n,
            "compliance": 1 - len(self.bad_seqs) / n if self.comp and n else None,
            "anomalies": self.meta["anomalies"],
            "critical": sum(a.severity == "critique" for a in self.anomalies) if self.detected else None,
            "coverage": sum(e["span_id"] in decision_spans for e in self.entries) / n if n else None,
            "integrity": self.chain_ok,
            "latency": sum(durations) / len(durations) if durations else None,
            "pending": None if self.meta["errors"] and not self.queue else sum(q["statut"] == PENDING for q in self.queue),
        }

    def agent_summary(self) -> str:
        """Résumé exécutif tel qu'écrit par le Rédacteur dans son rapport."""
        path = os.path.join(self.out, "rapport_gouvernance.md")
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return text.split("## Résumé exécutif", 1)[-1].split("\n- ", 1)[0].strip() if "## Résumé exécutif" in text else ""

    def inspection_state(self):
        """Objet attendu par gov.inspector.inspect."""
        return SimpleNamespace(entries=self.entries, out_dir=self.out, config=self.config, anomalies=self.anomalies,
                               _span_index=self.span_ids)


def _stamp(store: Store, out: str) -> tuple:
    """Change dès qu'un fichier de l'audit ou la base est modifié : invalide le cache."""
    paths = [store.db, store.registry] + [os.path.join(out, f) for f in
                                           ("journal.jsonl", "journal.anchor.json", "traces.jsonl", "agents.jsonl")]
    return tuple((os.stat(p).st_mtime_ns, os.stat(p).st_size) if os.path.exists(p) else None for p in paths)


@st.cache_resource(show_spinner=False, max_entries=64)
def _load(root: str, run_id: str, stamp: tuple) -> Audit:
    store = Store(root)
    run = store.run(run_id)
    out = run["out_dir"]
    journal = os.path.join(out, "journal.jsonl")
    spans = read_spans(out)
    messages = store.results(run_id, "message")
    if not messages:  # audits antérieurs : les messages ne sont connus que par leurs spans, sans contenu
        messages = [{"ordre": i, "expediteur": s["attributes"].get("message.from"), "destinataire": s["attributes"].get("message.to"),
                     "type": s["attributes"].get("message.type"), "mission": None, "contenu": None}
                    for i, s in enumerate((s for s in spans if s["name"] == "agent.message"), 1)]
    steps = store.results(run_id, "etape")
    return Audit(
        run_id=run_id, created_at=run["created_at"], scenario=run["scenario"], out=out, meta=run["meta"],
        entries=read_journal(journal) if os.path.exists(journal) else [], decisions=store.decisions(run_id),
        findings=store.results(run_id, "constat"), anomalies=[Anomaly(**a) for a in store.results(run_id, "anomalie")],
        recos=store.results(run_id, "recommandation"), steps=steps, queue=store.queue(run_id),
        interventions=store.interventions(run_id), agent_alerts=store.results(run_id, "alerte_agent"), messages=messages,
        blocked=[{"agent": s["titre"], "outil": t["outil"]} for s in steps for t in s["tools"] if t.get("bloque")],
        spans=spans, check=store.verify_run(run_id))


def load(store: Store, run_id: str) -> Audit:
    return _load(store.root, run_id, _stamp(store, store.run(run_id)["out_dir"]))


def history(store: Store, current: Audit, limit: int = 12) -> list:
    """Audits jusqu'à l'audit courant inclus, du plus ancien au plus récent (tendances et sparklines)."""
    older = [r for r in store.runs() if r["created_at"] <= current.created_at][:limit]
    return [load(store, r["run_id"]) for r in reversed(older) if os.path.isdir(r["out_dir"])]
