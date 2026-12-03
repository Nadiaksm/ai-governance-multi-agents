"""Un test par ligne du tableau « scénarios attendus » de l'évaluation."""
import json
import os
import re

from gov.journal import verify_with_anchor
from gov.scenarios import build_scenario
from gov.tamper import apply_tamper
from main import run


def _decisions(change=None, n=60):
    decs, _ = build_scenario("nominal", n)
    if change:
        change(decs)
    return decs


def _run(tmp_path, change=None, **kw):
    return run(decisions=_decisions(change), out=str(tmp_path), **kw)


def _rules(r):
    return {f["rule"] for f in r["comp"]["findings"]}


def _kinds(r):
    return {a.kind for a in r["anomaly_list"]}


def test_decision_normale(tmp_path):
    r = _run(tmp_path)
    assert r["chain_ok"] and r["violations"] == 0 and r["anomalies"] == 0 and r["review"] == []


def test_justification_absente(tmp_path):
    r = _run(tmp_path, lambda d: d[5].update(explanation=""))
    assert _rules(r) == {"TR-02"}


def test_source_de_donnees_absente(tmp_path):
    r = _run(tmp_path, lambda d: d[5].update(data_sources=[]))
    assert _rules(r) == {"TR-05"}


def test_decision_dupliquee(tmp_path):
    r = _run(tmp_path, lambda d: d[10].update(decision_id=d[9]["decision_id"]))
    assert "id_duplique" in _kinds(r)


def test_latence_excessive(tmp_path):
    r = _run(tmp_path, lambda d: d[5].update(latency_ms=2000.0))
    assert "outlier_latency_ms" in _kinds(r)


def test_decision_critique_sans_supervision(tmp_path):
    r = _run(tmp_path, lambda d: d[5].update(outcome="refus", human_review="none"))
    assert "TR-03" in _rules(r)
    assert [q["decision_id"] for q in r["review"]] == ["DEC-00005"]


def test_journal_modifie(tmp_path):
    _run(tmp_path)
    journal = str(tmp_path / "journal.jsonl")
    apply_tamper(journal, "modification")
    assert not verify_with_anchor(journal)["ok"]


def test_hausse_du_taux_de_refus(tmp_path):
    r = run(200, str(tmp_path), scenario="derive_modele")
    assert "derive_taux_refus" in _kinds(r)


def test_erreur_d_un_agent(tmp_path, monkeypatch):
    from gov.compliance import VerificateurConformite
    monkeypatch.setattr(VerificateurConformite, "check_all", lambda *a: 1 / 0)
    r = _run(tmp_path)
    assert r["errors"] and r["violations"] is None and r["chain_ok"]
    assert "AUDIT INCOMPLET" in open(r["report"], encoding="utf-8").read()


def test_outil_non_autorise(tmp_path):
    class Rogue:
        ok = True

        def chat(self, messages, tools=None, fmt=None):
            if fmt:
                return {"content": "{}"}
            if any(m["role"] == "tool" for m in messages):
                return {"content": "fin"}
            return {"content": "", "tool_calls": [{"function": {"name": "effacer_journal", "arguments": {}}}]}

    r = _run(tmp_path, llm=Rogue())
    assert r["blocked"] and not r["errors"] and os.path.getsize(tmp_path / "journal.jsonl")
    assert "tool.blocked" in {json.loads(l)["name"] for l in open(tmp_path / "traces.jsonl", encoding="utf-8")}


def test_rapport_fidele_aux_resultats(tmp_path):
    r = run(200, str(tmp_path))
    text = open(r["report"], encoding="utf-8").read()
    assert re.search(r"Non-conformités : \*\*(\d+)\*\*", text).group(1) == str(r["violations"])
    assert re.search(r"Anomalies : \*\*(\d+)\*\*", text).group(1) == str(r["anomalies"])
    assert f"Décisions auditées : **{len(r['entries'])}**" in text
    for reco in r["recos"]:
        assert reco["id"] in text
