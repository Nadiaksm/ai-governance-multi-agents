"""Persistance : un dossier par exécution (journal jamais écrasé), SQLite pour les décisions et résultats,
et un registre chaîné global qui ancre les empreintes des audits et les interventions humaines.

data/
  gouvernance.db              décisions, résultats, file de revue, interventions
  registre.jsonl(.anchor)     chaîne vérifiable : audits et interventions
  runs/<run_id>/              journal.jsonl, ancre, traces.jsonl, agents.jsonl, rapport
"""
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from gov import registry
from gov.journal import canonical, read_journal, verify_with_anchor

ACTIONS = {"valider": "validée", "rejeter": "rejetée", "investiguer": "investigation demandée"}
PENDING = "à examiner"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, created_at TEXT, scenario TEXT, out_dir TEXT, meta TEXT);
CREATE TABLE IF NOT EXISTS decisions(run_id TEXT, position INTEGER, decision_id TEXT, payload TEXT, PRIMARY KEY(run_id, position));
CREATE TABLE IF NOT EXISTS results(run_id TEXT, kind TEXT, position INTEGER, payload TEXT, PRIMARY KEY(run_id, kind, position));
CREATE TABLE IF NOT EXISTS interventions(registry_seq INTEGER PRIMARY KEY, hash TEXT, run_id TEXT, item INTEGER, payload TEXT);
"""


class Store:
    def __init__(self, root: str = "data"):
        self.root = root
        self.db = os.path.join(root, "gouvernance.db")
        self.registry = os.path.join(root, "registre.jsonl")
        os.makedirs(os.path.join(root, "runs"), exist_ok=True)
        with closing(self._connect()) as c:
            c.executescript(SCHEMA)

    def _connect(self):
        c = sqlite3.connect(self.db, timeout=10, isolation_level=None)
        c.row_factory = sqlite3.Row
        return c

    def new_run_dir(self):
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
        path = os.path.join(self.root, "runs", run_id)
        os.makedirs(path)
        return run_id, path

    # --- écriture d'un audit ---
    def save_run(self, run_id: str, scenario: str, state):
        results = {
            "constat": (state.comp or {}).get("findings", []),
            "anomalie": [a.__dict__ for a in state.anomalies],
            "recommandation": state.recos,
            "etape": state.steps,
            "revue": state.review,
            "alerte_agent": state.agent_alerts,
            "message": state.messages,
            "blocage": state.blocked,
        }
        meta = {"chain_ok": state.chain.get("ok") if state.verified else None,
                "violations": len(state.comp["findings"]) if state.comp else None,
                "anomalies": len(state.anomalies) if state.detected else None,
                "errors": state.errors, "tamper": state.tamper,
                "chain_reason": state.chain.get("reason") if state.verified else None,
                "config": state.config, "skipped": state.skipped, "notes": state.notes}
        with closing(self._connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                self._check_registry(c)
                c.execute("INSERT INTO runs VALUES(?,?,?,?,?)",
                          (run_id, registry.now_iso(), scenario, os.path.abspath(state.out_dir), canonical(meta)))
                # source des décisions : permet de nommer celles qui disparaîtraient du journal
                c.executemany("INSERT INTO decisions VALUES(?,?,?,?)",
                              [(run_id, i, str(d.get("decision_id")), canonical(d)) for i, d in enumerate(state.decisions)])
                c.executemany("INSERT INTO results VALUES(?,?,?,?)",
                              [(run_id, kind, i, json.dumps(r, ensure_ascii=False, sort_keys=True, default=str))
                               for kind, rows in results.items() for i, r in enumerate(rows)])
                registry.append(self.registry, "audit", {"run_id": run_id, **self._fingerprint(c, run_id, state.out_dir)})
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise

    def _fingerprint(self, c, run_id, out_dir):
        h = hashlib.sha256()
        for table, order in (("runs", "run_id"), ("decisions", "position"), ("results", "kind, position")):
            for row in c.execute(f"SELECT * FROM {table} WHERE run_id=? ORDER BY {order}", (run_id,)):
                h.update(canonical(list(row)).encode("utf-8"))
        journal = os.path.join(out_dir, "journal.jsonl")
        entries = read_journal(journal) if os.path.exists(journal) else []
        agents, _ = registry.read(os.path.join(out_dir, "agents.jsonl"))
        return {"db_sha256": h.hexdigest(), "journal_entries": len(entries),
                "journal_last_hash": entries[-1]["hash"] if entries else None,
                "agents_last_hash": agents[-1]["hash"] if agents else None}

    # --- lecture ---
    def runs(self) -> list:
        with closing(self._connect()) as c:
            return [{**dict(r), "meta": json.loads(r["meta"])} for r in c.execute("SELECT * FROM runs ORDER BY created_at DESC")]

    def run(self, run_id: str) -> dict:
        return next(r for r in self.runs() if r["run_id"] == run_id)

    def results(self, run_id: str, kind: str) -> list:
        with closing(self._connect()) as c:
            return [json.loads(r["payload"]) for r in
                    c.execute("SELECT payload FROM results WHERE run_id=? AND kind=? ORDER BY position", (run_id, kind))]

    def decisions(self, run_id: str) -> list:
        with closing(self._connect()) as c:
            return [json.loads(r["payload"]) for r in
                    c.execute("SELECT payload FROM decisions WHERE run_id=? ORDER BY position", (run_id,))]

    def interventions(self, run_id: str = None) -> list:
        sql, args = "SELECT payload FROM interventions", ()
        if run_id:
            sql, args = sql + " WHERE run_id=?", (run_id,)
        with closing(self._connect()) as c:
            return [json.loads(r["payload"]) for r in c.execute(sql + " ORDER BY registry_seq", args)]

    def queue(self, run_id: str) -> list:
        """File de revue avec le statut issu de la dernière intervention."""
        last = {i["item"]: i for i in self.interventions(run_id)}
        return [{**q, "statut": ACTIONS[last[q["item"]]["action"]] if q["item"] in last else PENDING}
                for q in self.results(run_id, "revue")]

    # --- intervention humaine ---
    def add_intervention(self, run_id: str, item: int, action: str, auteur: str, commentaire: str) -> dict:
        """Ajoute une intervention à la chaîne ; les entrées existantes ne sont jamais modifiées."""
        auteur, commentaire = (auteur or "").strip(), (commentaire or "").strip()
        if action not in ACTIONS:
            raise ValueError(f"action inconnue : {action}")
        if not auteur or not commentaire:
            raise ValueError("l'auteur et le commentaire sont obligatoires")
        case = next((q for q in self.results(run_id, "revue") if q["item"] == item), None)
        if case is None:
            raise ValueError(f"élément {item} absent de la file de revue de {run_id}")
        data = {"run_id": run_id, "item": item, "seq": case["seq"], "decision_id": case["decision_id"],
                "action": action, "auteur": auteur, "commentaire": commentaire, "date": registry.now_iso()}
        with closing(self._connect()) as c:
            c.execute("BEGIN IMMEDIATE")  # verrou : un seul écrivain du registre à la fois
            try:
                self._check_registry(c)
                rec = registry.append(self.registry, "intervention", data)
                c.execute("INSERT INTO interventions VALUES(?,?,?,?,?)", (rec["seq"], rec["hash"], run_id, item, canonical(data)))
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
        return data

    # --- vérification ---
    def _check_registry(self, c):
        res = self._verify_registry(c)
        if not res["ok"]:
            raise ValueError(f"registre non fiable, écriture refusée : {res['reason']}")

    def _verify_registry(self, c) -> dict:
        res = registry.verify(self.registry)
        if not res["ok"]:
            return res
        records, _ = registry.read(self.registry)
        chain = [(r["seq"], r["hash"], canonical(r["data"])) for r in records if r["type"] == "intervention"]
        rows = [(r["registry_seq"], r["hash"], r["payload"]) for r in
                c.execute("SELECT registry_seq, hash, payload FROM interventions ORDER BY registry_seq")]
        if chain != rows:
            return {"ok": False, "reason": "les interventions de la base diffèrent du registre chaîné"}
        audits = {r["data"]["run_id"] for r in records if r["type"] == "audit"}
        runs = {r["run_id"] for r in c.execute("SELECT run_id FROM runs")}
        if audits != runs:
            return {"ok": False, "reason": "des audits ont été ajoutés ou retirés hors du registre"}
        return res

    def verify_registry(self) -> dict:
        with closing(self._connect()) as c:
            return self._verify_registry(c)

    def verify_run(self, run_id: str) -> dict:
        """Compare l'état actuel d'un audit à l'empreinte inscrite dans le registre."""
        records, _ = registry.read(self.registry)
        ref = next((r["data"] for r in records if r["type"] == "audit" and r["data"]["run_id"] == run_id), None)
        reg = self.verify_registry()
        if not reg["ok"]:
            return reg
        if ref is None:
            return {"ok": False, "reason": "audit absent du registre"}
        out = self.run(run_id)["out_dir"]
        with closing(self._connect()) as c:
            cur = self._fingerprint(c, run_id, out)
        labels = {"db_sha256": "données SQLite modifiées", "journal_entries": "nombre d'entrées du journal modifié",
                  "journal_last_hash": "journal modifié", "agents_last_hash": "registre des agents modifié"}
        for key, label in labels.items():
            if cur[key] != ref[key]:
                return {"ok": False, "reason": label}
        agents = registry.verify(os.path.join(out, "agents.jsonl"))
        if not agents["ok"]:
            return {"ok": False, "reason": "registre des agents : " + agents["reason"]}
        # l'état du journal à la fin de l'audit (altéré ou non) ne doit plus avoir bougé
        journal = verify_with_anchor(os.path.join(out, "journal.jsonl"))
        if self.run(run_id)["meta"]["chain_ok"] and not journal["ok"]:
            return {"ok": False, "reason": "journal : " + journal["reason"]}
        return {"ok": True, "reason": "audit conforme à l'empreinte du registre"}

    def report_with_interventions(self, run_id: str) -> str:
        """Rapport d'origine (inchangé sur disque) suivi des interventions enregistrées depuis."""
        from gov.docs import table
        path = os.path.join(self.run(run_id)["out_dir"], "rapport_gouvernance.md")
        text = open(path, encoding="utf-8").read() if os.path.exists(path) else "# Rapport indisponible\n"
        lines = ["", "## Annexe : interventions humaines", "", f"Registre : {self.verify_registry()['reason']}.", ""]
        items = self.interventions(run_id)
        if items:
            lines += table(["Date", "Auteur", "Décision", "Action", "Commentaire"],
                           [[i["date"], i["auteur"], i["decision_id"], ACTIONS[i["action"]], i["commentaire"]] for i in items])
        else:
            lines.append("Aucune intervention enregistrée.")
        left = sum(q["statut"] == PENDING for q in self.queue(run_id))
        lines += ["", f"Éléments restant à examiner : {left}."]
        return text + "\n".join(lines) + "\n"
