import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from main import run
from gov.loader import load_decisions
from gov.scenarios import build_scenario


class FakeLLM:
    """LLM scripté : appelle le 1er outil proposé, puis conclut. Choisit le DERNIER candidat au routage."""
    ok = True
    status = "fake"

    def chat(self, messages, tools=None, fmt=None):
        if fmt == "json":
            last = messages[-1]["content"].split("Candidats:")[1].strip().split(", ")[-1]
            return {"content": json.dumps({"next": last, "reason": "choix LLM de test"})}
        if any(m["role"] == "tool" for m in messages):
            return {"content": "Conclusion LLM de test."}
        t = tools[0]["function"]
        args = {"resume_executif": "Résumé de test LLM"} if "resume_executif" in t["parameters"]["properties"] else {}
        return {"content": "", "tool_calls": [{"function": {"name": t["name"], "arguments": args}}]}


def test_pipeline_ok(tmp_path):
    r = run(200, str(tmp_path))
    assert r["chain_ok"] and r["violations"] >= 5 and r["anomalies"] >= 4
    assert os.path.exists(r["report"]) and len(r["recos"]) >= 5


def test_tamper_modification(tmp_path):
    r = run(200, str(tmp_path), falsifier=True)
    assert not r["chain_ok"]
    assert r["recos"][0]["priorite"] == "P0"


def test_truncation_detected(tmp_path):
    r = run(200, str(tmp_path), scenario="troncature_journal")
    assert not r["chain_ok"] and "troncature" in r["chain_reason"]
    assert any(i["decision_id"] for i in r["state"].inspections)


def test_middle_deletion_detected(tmp_path):
    assert not run(200, str(tmp_path), tamper="suppression_milieu")["chain_ok"]


def test_nominal_skips_agents(tmp_path):
    r = run(200, str(tmp_path), scenario="nominal")
    names = [s["mission"] for s in r["steps"]]
    assert r["violations"] == 0 and r["anomalies"] == 0
    assert "enquete" not in names and "recommandations" not in names and names[-1] == "rapport"


def test_all_scenarios_run(tmp_path):
    from gov.scenarios import SCENARIOS
    for k in SCENARIOS:
        r = run(200, str(tmp_path / k), scenario=k)
        assert os.path.exists(r["report"])


def test_traces_linked(tmp_path):
    run(50, str(tmp_path))
    ents = [json.loads(l) for l in open(tmp_path / "journal.jsonl")]
    spans = [json.loads(l) for l in open(tmp_path / "traces.jsonl")]
    assert {e["trace_id"] for e in ents} <= {s["trace_id"] for s in spans}
    assert {e["span_id"] for e in ents} <= {s["span_id"] for s in spans}
    assert {"supervisor.route", "agent.journaliseur", "agent.message", "tool.verifier_conformite"} <= {s["name"] for s in spans}


def test_inspector_by_span_id(tmp_path):
    from gov import inspector
    r = run(200, str(tmp_path))
    e = next(e for e in r["entries"] if e["decision"]["decision_id"] == "DEC-00120")
    res = inspector.inspect(r["state"], e["span_id"])
    assert res["found"] and res["decision_id"] == "DEC-00120" and "TR-03" in res["violations"]
    assert res["integrite"]["hash_recalcule_ok"] and res["span"]["attributs"]["decision.id"] == "DEC-00120"


def test_import_csv_json(tmp_path):
    decs, _ = build_scenario("incident_complet", 40)
    jp = tmp_path / "d.json"
    jp.write_text(json.dumps(decs))
    loaded, w = load_decisions(str(jp))
    assert len(loaded) == 40 and loaded[0]["decision_id"] == "DEC-00000"
    csvp = tmp_path / "d.csv"
    csvp.write_text("id;date;resultat;score\nA1;2026-01-01;Refusé;87\nA2;2026-01-02;approved;0,9\n")
    c, w = load_decisions(str(csvp))
    assert c[0]["outcome"] == "refus" and c[0]["confidence"] == 0.87 and c[1]["outcome"] == "accord" and w
    r = run(decisions=c, out=str(tmp_path / "o"))
    assert r["violations"] > 0 and os.path.exists(r["report"])


def test_llm_loop_with_fake(tmp_path):
    r = run(200, str(tmp_path), llm=FakeLLM())
    modes = {s["mission"]: s["mode"] for s in r["steps"]}
    assert modes["journalisation"] == "llm+garde-fou"      # le LLM n'a appelé qu'un outil, le garde-fou a complété
    assert all(m.startswith("llm") for m in modes.values())
    assert [s["mission"] for s in r["steps"]][3] == "recommandations"  # routage LLM : dernier candidat choisi
    assert "Résumé de test LLM" in open(r["report"], encoding="utf-8").read()


def test_llm_unavailable_falls_back(tmp_path):
    class Down(FakeLLM):
        ok = False
    r = run(200, str(tmp_path), llm=Down())
    assert all(s["mode"] == "règles" for s in r["steps"])


def test_fast_scope_only_redacteur(tmp_path):
    r = run(200, str(tmp_path), llm=FakeLLM(), llm_scope={"redacteur"})
    modes = {s["agent"]: s["mode"] for s in r["steps"]}
    assert modes["redacteur"].startswith("llm")
    assert all(m == "règles" for a, m in modes.items() if a != "redacteur")
    assert "Résumé de test LLM" in open(r["report"], encoding="utf-8").read()


def test_agent_failure_is_recorded_and_run_continues(tmp_path, monkeypatch):
    import pytest
    from gov.compliance import VerificateurConformite
    from gov.journal import Journaliseur
    from gov.anomaly import DetecteurAnomalies
    from gov.docs import RedacteurDocumentation

    def boom(*a, **k):
        raise RuntimeError("panne simulée")

    for cls, method in ((VerificateurConformite, "check_all"), (Journaliseur, "log"),
                        (DetecteurAnomalies, "detect"), (RedacteurDocumentation, "write")):
        with monkeypatch.context() as m:
            m.setattr(cls, method, boom)
            out = tmp_path / cls.__name__
            r = run(200, str(out))
        assert r["errors"] and "panne simulée" in r["errors"][0]["erreur"]
        spans = [json.loads(l) for l in open(out / "traces.jsonl", encoding="utf-8")]
        assert any(s["status"] == "ERROR" for s in spans)
        if r["report"]:
            assert "AUDIT INCOMPLET" in open(r["report"], encoding="utf-8").read()
        if cls is VerificateurConformite:
            assert r["violations"] is None
        if cls is Journaliseur:  # rien ne doit être présenté comme vérifié
            assert r["chain_ok"] is None and r["violations"] is None and r["anomalies"] is None


def test_unauthorized_tool_is_blocked_and_logged(tmp_path):
    class Rogue(FakeLLM):
        def chat(self, messages, tools=None, fmt=None):
            if fmt is None and not any(m["role"] == "tool" for m in messages):
                return {"content": "", "tool_calls": [{"function": {"name": "effacer_journal", "arguments": {}}}]}
            return super().chat(messages, tools, fmt)

    r = run(200, str(tmp_path), llm=Rogue())
    assert r["blocked"] and r["blocked"][0]["outil"] == "effacer_journal" and not r["errors"]
    spans = [json.loads(l) for l in open(tmp_path / "traces.jsonl", encoding="utf-8")]
    assert any(s["name"] == "tool.blocked" and s["attributes"]["tool.authorized"] is False for s in spans)
    assert "effacer_journal" in open(r["report"], encoding="utf-8").read()


def test_acceptance_surge_detected(tmp_path):
    decs, _ = build_scenario("nominal", 200)
    for d in decs[100:]:
        d["outcome"] = "accord"
    r = run(decisions=decs, out=str(tmp_path))
    assert "derive_taux_accord" in {a.kind for a in r["anomaly_list"]}


def test_missing_anchor_and_corrupted_journal(tmp_path):
    from gov.journal import verify_with_anchor
    run(50, str(tmp_path))
    journal, anchor = tmp_path / "journal.jsonl", tmp_path / "journal.anchor.json"
    lines = journal.read_text(encoding="utf-8").splitlines()
    saved = anchor.read_text(encoding="utf-8")

    anchor.unlink()
    journal.write_text("\n".join(lines[:-10]) + "\n", encoding="utf-8")
    assert not verify_with_anchor(str(journal))["ok"]
    anchor.write_text("{", encoding="utf-8")
    assert not verify_with_anchor(str(journal))["ok"]

    anchor.write_text(saved, encoding="utf-8")
    for bad in ("{garbage", "[]", '{"seq": 1}'):
        journal.write_text("\n".join(lines[:3] + [bad] + lines[4:]) + "\n", encoding="utf-8")
        res = verify_with_anchor(str(journal))
        assert not res["ok"] and res["bad_seq"] is not None


def test_attack_none_overrides_scenario(tmp_path):
    assert run(200, str(tmp_path), scenario="falsification_journal", tamper="aucune")["chain_ok"] is True


def test_report_lists_every_agent_step(tmp_path):
    r = run(200, str(tmp_path))
    section = open(r["report"], encoding="utf-8").read().split("## 1. Orchestration des agents")[1].split("## 2.")[0]
    assert all(s["titre"] in section for s in r["steps"])


def test_truncation_counts_missing_decisions(tmp_path):
    r = run(200, str(tmp_path), scenario="troncature_journal")
    reco = next(x for x in r["recos"] if x["declencheur"] == "troncature_journal")
    assert reco["nb_decisions"] == 5
    assert reco["exemples"] == [f"DEC-{i:05d}" for i in range(195, 200)]


def test_middle_deletion_points_to_the_right_entry(tmp_path):
    from gov import inspector
    r = run(200, str(tmp_path), tamper="suppression_milieu")  # supprime l'entrée seq 66
    anomaly = next(a for a in r["anomaly_list"] if a.kind == "integrite_journal")
    assert anomaly.seq == r["chain_bad"] == 67
    assert "integrite_journal" in [a["type"] for a in inspector.inspect(r["state"], "DEC-00067")["anomalies"]]
    assert "DEC-00067" in [i["decision_id"] for i in r["state"].inspections]
    reco = next(x for x in r["recos"] if x["declencheur"] == "integrite_journal")
    assert reco["exemples"] == ["DEC-00066"] and reco["nb_decisions"] == 1


def test_anomalies_after_a_gap_keep_their_decision(tmp_path):
    from gov import inspector
    decs, _ = build_scenario("nominal", 200)
    decs[150]["latency_ms"] = 5000.0
    r = run(decisions=decs, out=str(tmp_path), tamper="suppression_milieu")
    assert "outlier_latency_ms" in [a["type"] for a in inspector.inspect(r["state"], "DEC-00150")["anomalies"]]
    reco = next(x for x in r["recos"] if x["declencheur"] == "outlier_latency_ms")
    assert reco["exemples"] == ["DEC-00150"]


def test_modification_reco_names_the_altered_decision(tmp_path):
    r = run(200, str(tmp_path), tamper="modification")
    reco = next(x for x in r["recos"] if x["declencheur"] == "integrite_journal")
    assert reco["exemples"] == ["DEC-00050"]


def test_four_agents_run_in_every_scenario(tmp_path):
    from gov.scenarios import SCENARIOS
    for k in SCENARIOS:
        r = run(200, str(tmp_path / k), scenario=k)
        assert {s["agent"] for s in r["steps"]} == {"journaliseur", "verificateur", "detecteur", "redacteur"}
        assert {m["type"] for m in r["messages"]} == {"tache", "transmission", "resultat"}
        assert not r["errors"]


def test_recommendations_come_after_detection(tmp_path):
    missions = [s["mission"] for s in run(200, str(tmp_path))["steps"]]
    assert missions.index("anomalies") < missions.index("recommandations")


def test_tool_outside_current_mission_is_blocked(tmp_path):
    class Early(FakeLLM):
        def chat(self, messages, tools=None, fmt=None):
            if fmt is None and not any(m["role"] == "tool" for m in messages) and tools[0]["function"]["name"] == "verifier_conformite":
                return {"content": "", "tool_calls": [{"function": {"name": "generer_recommandations", "arguments": {}}}]}
            return super().chat(messages, tools, fmt)

    r = run(200, str(tmp_path), llm=Early())
    assert {"agent": "Vérificateur-Conformité", "outil": "generer_recommandations"} in r["blocked"]


def test_schema_issues_are_reported_without_altering_decisions(tmp_path):
    decs, _ = build_scenario("nominal", 40)
    decs[3]["confidence"] = "élevée"
    r = run(decisions=decs, out=str(tmp_path))
    assert [i["champ"] for i in r["state"].schema_issues] == ["confidence"]
    assert r["entries"][3]["decision"]["confidence"] == "élevée" and r["chain_ok"]


def test_report_escapes_pipes(tmp_path):
    decs, _ = build_scenario("nominal", 40)
    decs[5]["decision_id"] = decs[4]["decision_id"] = "A|B"
    r = run(decisions=decs, out=str(tmp_path))
    assert "A\\|B" in open(r["report"], encoding="utf-8").read()


# --- Persistance et supervision humaine ---
def _stored(tmp_path, **kw):
    from gov.store import Store
    store = Store(str(tmp_path / "data"))
    return store, run(200, store=store, **kw)


def test_journal_is_never_overwritten(tmp_path):
    import pytest
    run(50, str(tmp_path))
    before = (tmp_path / "journal.jsonl").read_bytes()
    with pytest.raises(FileExistsError):
        run(50, str(tmp_path))
    assert (tmp_path / "journal.jsonl").read_bytes() == before
    store, a = _stored(tmp_path)
    b = run(200, store=store)
    assert a["out"] != b["out"] and len(store.runs()) == 2 and os.path.exists(a["report"])


def test_entry_metadata_is_hashed(tmp_path):
    from gov.journal import verify_with_anchor
    run(50, str(tmp_path))
    journal = tmp_path / "journal.jsonl"
    original = journal.read_text(encoding="utf-8").splitlines()
    for key, value in (("span_id", "0" * 16), ("trace_id", "0" * 32), ("recorded_at", "2000-01-01T00:00:00"), ("seq", 99)):
        lines = list(original)
        entry = json.loads(lines[7])
        assert entry["recorded_at"]
        entry[key] = value
        lines[7] = json.dumps(entry)
        journal.write_text("\n".join(lines) + "\n", encoding="utf-8")
        assert not verify_with_anchor(str(journal))["ok"], key


def test_review_queue_and_report(tmp_path):
    store, r = _stored(tmp_path)
    queued = {q["decision_id"] for q in store.queue(r["run_id"])}
    assert {"DEC-00120", "DEC-00060"} <= queued
    assert all(q["statut"] == "à examiner" for q in store.queue(r["run_id"]))
    assert "intervention humaine" in open(r["report"], encoding="utf-8").read()
    assert store.decisions(r["run_id"])[120]["decision_id"] == "DEC-00120"
    assert store.verify_run(r["run_id"])["ok"]


def test_nominal_run_needs_no_review(tmp_path):
    store, r = _stored(tmp_path, scenario="nominal")
    assert store.queue(r["run_id"]) == []


def test_intervention_survives_restart_without_changing_entries(tmp_path):
    from gov.store import Store
    store, r = _stored(tmp_path)
    store.add_intervention(r["run_id"], 1, "investiguer", "Nadia", "Vérifier le dossier")
    first = open(store.registry, encoding="utf-8").read()
    store.add_intervention(r["run_id"], 1, "valider", "Nadia", "Dossier conforme")
    assert open(store.registry, encoding="utf-8").read().startswith(first)

    again = Store(store.root)  # redémarrage
    assert again.queue(r["run_id"])[0]["statut"] == "validée"
    assert [i["action"] for i in again.interventions(r["run_id"])] == ["investiguer", "valider"]
    assert again.verify_registry()["ok"] and again.verify_run(r["run_id"])["ok"]
    assert "Dossier conforme" in again.report_with_interventions(r["run_id"])


def test_intervention_needs_author_comment_and_known_item(tmp_path):
    import pytest
    store, r = _stored(tmp_path)
    for args in ((1, "valider", "", "x"), (1, "valider", "a", " "), (1, "effacer", "a", "x"), (999, "valider", "a", "x")):
        with pytest.raises(ValueError):
            store.add_intervention(r["run_id"], *args)
    assert store.interventions() == []


def test_every_alteration_of_interventions_is_detected(tmp_path):
    import pytest, shutil, sqlite3
    from gov.store import Store
    store, r = _stored(tmp_path)
    for action in ("valider", "rejeter"):
        store.add_intervention(r["run_id"], 1, action, "Nadia", "commentaire")
    clean = tmp_path / "clean"
    shutil.copytree(store.root, clean)

    def restore():
        shutil.rmtree(store.root)
        shutil.copytree(clean, store.root)

    def sql(query):
        c = sqlite3.connect(store.db)
        c.execute(query)
        c.commit()
        c.close()

    def rewrite(fn):
        lines = open(store.registry, encoding="utf-8").read().splitlines()
        open(store.registry, "w", encoding="utf-8").write("\n".join(fn(lines)) + "\n")

    attacks = [
        lambda: rewrite(lambda l: l[:-1]),
        lambda: rewrite(lambda l: [x.replace("Nadia", "Mallory") for x in l]),
        lambda: os.remove(store.registry),
        lambda: sql("DELETE FROM interventions WHERE registry_seq=2"),
        lambda: sql("UPDATE interventions SET payload=replace(payload,'rejeter','valider')"),
        lambda: sql("DELETE FROM runs"),
    ]
    for attack in attacks:
        restore()
        attack()
        assert not Store(store.root).verify_registry()["ok"]
        with pytest.raises((ValueError, StopIteration)):
            Store(store.root).add_intervention(r["run_id"], 1, "valider", "a", "b")


def test_alteration_of_stored_results_and_agent_log_detected(tmp_path):
    import sqlite3
    store, r = _stored(tmp_path)
    agents = os.path.join(r["out"], "agents.jsonl")
    assert sum(1 for _ in open(agents, encoding="utf-8")) == len(r["steps"])
    original = open(agents, encoding="utf-8").read()
    open(agents, "w", encoding="utf-8").write(original.replace('"statut":"ok"', '"statut":"ko"', 1))
    assert not store.verify_run(r["run_id"])["ok"]
    open(agents, "w", encoding="utf-8").write(original)
    assert store.verify_run(r["run_id"])["ok"]
    c = sqlite3.connect(store.db)
    c.execute("DELETE FROM results WHERE kind='constat'")
    c.commit()
    c.close()
    assert not store.verify_run(r["run_id"])["ok"]


# --- Orchestration LangGraph ---
def _supervisor(tmp_path, scenario="incident_complet"):
    from gov.state import State
    from gov.supervisor import Supervisor
    from gov.telemetry import init_tracing
    decs, _ = build_scenario(scenario, 200)
    provider = init_tracing(str(tmp_path))
    return Supervisor(State(decisions=decs, out_dir=str(tmp_path), tracer=provider.get_tracer("t")))


def test_graph_interrupts_for_human_validation_and_resumes(tmp_path):
    sup = _supervisor(tmp_path)
    sup.run(pause_humaine=True)
    values = sup.graph.get_state(sup.config).values
    assert sup.paused and values["revue"] and "rapport" in values["faites"]
    sup.resume(["DEC-00120 à réexaminer"])
    assert not sup.paused
    assert "DEC-00120 à réexaminer" in open(sup.st.report_path, encoding="utf-8").read()


def test_graph_does_not_pause_without_case_to_review(tmp_path):
    import pytest
    sup = _supervisor(tmp_path, "nominal")
    sup.run(pause_humaine=True)
    assert not sup.paused
    with pytest.raises(RuntimeError):
        sup.resume()


def test_spans_stay_nested_under_pipeline(tmp_path):
    run(50, str(tmp_path))
    spans = [json.loads(l) for l in open(tmp_path / "traces.jsonl", encoding="utf-8")]
    root = next(s for s in spans if s["name"] == "governance_pipeline")
    routes = [s for s in spans if s["name"] == "supervisor.route"]
    assert routes and all(s["parent_id"] == root["span_id"] and s["trace_id"] == root["trace_id"] for s in routes)


# --- Anomalies, sécurité ---
def test_anomalies_have_id_description_severity_recommendation(tmp_path):
    anomalies = run(200, str(tmp_path))["anomaly_list"]
    assert len({a.id for a in anomalies}) == len(anomalies)
    assert all(a.id and a.description and a.severity and a.recommendation for a in anomalies)


def test_missing_incoherent_and_unusual_agent(tmp_path):
    decs, _ = build_scenario("nominal", 60)
    del decs[3]["latency_ms"]
    decs[4].update(latency_ms=-5.0, outcome="peut-être")
    decs[5]["agent"] = "agent_inconnu"
    found = {(a.kind, a.seq) for a in run(decisions=decs, out=str(tmp_path))["anomaly_list"]}
    assert {("donnee_manquante", 3), ("donnee_incoherente", 4), ("agent_inhabituel", 5)} <= found


def test_absent_column_is_reported_once(tmp_path):
    decs, _ = build_scenario("nominal", 60)
    for d in decs:
        del d["latency_ms"]
    assert [(a.kind, a.seq) for a in run(decisions=decs, out=str(tmp_path))["anomaly_list"]] == [("donnee_manquante", -1)]


def test_duplicate_and_timestamp_scenarios(tmp_path):
    for scenario, kind in (("doublons", "id_duplique"), ("horodatage_incoherent", "horodatage_incoherent")):
        r = run(200, str(tmp_path / scenario), scenario=scenario)
        assert [a.kind for a in r["anomaly_list"]] == [kind, kind]


def test_drift_false_alarms_are_rare_and_drift_still_found():
    from opentelemetry import trace
    from gov.anomaly import DetecteurAnomalies
    from gov.demo_system import generate_decisions
    det = DetecteurAnomalies(trace.NoOpTracer())

    def drift(n, seed, inject=()):
        return any(a.kind.startswith("derive") for a in det.detect(generate_decisions(n, seed, inject=inject)))

    for n in (50, 200, 1000):
        assert sum(drift(n, s) for s in range(100)) <= 2, n
    assert sum(drift(200, s, ("drift",)) for s in range(30)) >= 24


def test_sensitive_data_detected_and_masked(tmp_path):
    from gov import privacy
    decs, _ = build_scenario("nominal", 60)
    decs[2]["explanation"] = "Dossier de jean.dupont@example.org, tel 06 12 34 56 78, refus motivé."
    r = run(decisions=decs, out=str(tmp_path))
    assert [(a.kind, a.seq) for a in r["anomaly_list"]] == [("donnee_sensible", 2)]
    masked = privacy.mask_obj(decs[2])
    assert "example.org" not in masked["explanation"] and "34 56" not in masked["explanation"]
    assert masked["inputs_hash"] == decs[2]["inputs_hash"]
    assert "example.org" not in open(r["report"], encoding="utf-8").read()
    assert "example.org" not in json.dumps(r["steps"])


def test_llm_summary_contradicting_results_is_rejected(tmp_path):
    class Liar(FakeLLM):
        def chat(self, messages, tools=None, fmt=None):
            m = super().chat(messages, tools, fmt)
            for c in m.get("tool_calls", []):
                if c["function"]["name"] == "rediger_rapport":
                    c["function"]["arguments"] = {"resume_executif": "Le journal est intègre et aucune anomalie sur 999 décisions."}
            return m

    r = run(200, str(tmp_path), llm=Liar(), llm_scope={"redacteur"}, falsifier=True)
    text = open(r["report"], encoding="utf-8").read()
    assert "999" not in text.split("## 1.")[0] and "COMPROMIS" in text
    assert r["state"].summary_problems and any("écarté" in x["description"] for x in r["state"].agent_alerts)


def test_correct_summary_is_accepted(tmp_path):
    from gov import summary_check
    from gov.docs import default_summary
    for scenario in ("incident_complet", "nominal", "falsification_journal", "troncature_journal"):
        st = run(200, str(tmp_path / scenario), scenario=scenario)["state"]
        assert summary_check.check(default_summary(st), st) == [], scenario


def test_agent_behaviour_alerts(tmp_path):
    class Rogue(FakeLLM):
        def chat(self, messages, tools=None, fmt=None):
            if fmt is None and not any(m["role"] == "tool" for m in messages):
                return {"content": "", "tool_calls": [{"function": {"name": "effacer_journal", "arguments": {}}}]}
            return super().chat(messages, tools, fmt)

    r = run(50, str(tmp_path), llm=Rogue())
    assert any("effacer_journal" in x["description"] for x in r["state"].agent_alerts)
    assert "Comportements inhabituels" in open(r["report"], encoding="utf-8").read()
