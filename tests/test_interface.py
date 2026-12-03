"""Interface GovernAI : chaque page s'affiche, et les fonctions interactives agissent réellement."""
import os

import pytest
from streamlit.testing.v1 import AppTest

from gov.store import Store
from main import run
from ui import registry

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app.py")
VIEW = """
from ui import context, registry
registry.PAGES[{key!r}][3](context.audit())
"""


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("GOV_DATA", str(tmp_path / "data"))
    return str(tmp_path / "data")


def view(key):
    return AppTest.from_string(VIEW.format(key=key), default_timeout=90).run()


def click(app, key):
    app.button(key=key).click().run()
    assert not app.exception, app.exception


@pytest.mark.parametrize("scenario", ["incident_complet", "nominal", "troncature_journal"])
def test_every_page_renders(root, scenario):
    run(200, store=Store(root), scenario=scenario)
    for key in registry.PAGES:
        app = view(key)
        assert not app.exception, (key, app.exception)


@pytest.mark.parametrize("mission", ["journalisation", "conformite", "anomalies", "rapport"])
def test_pages_survive_agent_failure(root, mission):
    result = run(80, store=Store(root), fail_mission=mission)
    assert result["errors"]
    for key in registry.PAGES:
        app = view(key)
        assert not app.exception, (key, app.exception)


def test_app_launches_an_audit_from_the_top_bar(root):
    app = AppTest.from_file(APP, default_timeout=90).run()
    assert not app.exception
    click(app, "run_audit")
    assert len(Store(root).runs()) == 1


def test_tamper_simulation_is_isolated_and_restorable(root):
    result = run(120, store=Store(root), scenario="nominal")
    journal = os.path.join(result["out"], "journal.jsonl")
    original = open(journal, encoding="utf-8").read()
    app = view("trail")
    click(app, "tr_tamper")
    assert any("compromis" in d.value.to_string() for d in app.dataframe)
    assert open(journal, encoding="utf-8").read() == original
    click(app, "tr_restore")
    assert not any("compromis" in d.value.to_string() for d in app.dataframe)


def test_intervention_is_recorded(root):
    store = Store(root)
    result = run(200, store=store)
    app = view("oversight")
    app.text_area[0].set_value("Vérifié en test")
    next(b for b in app.button if b.label.startswith("Enregistrer")).click().run()
    assert not app.exception
    assert [i["commentaire"] for i in store.interventions(result["run_id"])] == ["Vérifié en test"]


def test_simulation_lab_runs_and_compares(root):
    app = view("lab")
    click(app, "lab_run")
    last = app.session_state["lab_result"]
    assert last["truth"][0]["injectes"] == last["truth"][0]["detectes"] > 0
    assert last["after"]["Non-conformités"] > last["before"]["Non-conformités"]


def test_history_lists_past_audits(root):
    run(100, store=Store(root))
    run(100, store=Store(root), scenario="nominal")
    app = view("history")
    assert len(app.dataframe[0].value) == 2
    assert all(d.endswith((" ms", " s")) for d in app.dataframe[0].value["Durée"])


def test_structured_report_has_every_section(root):
    from gov import report_center
    from ui import data
    store = Store(root)
    audit = data.load(store, run(200, store=store)["run_id"])
    report = report_center.build(audit)
    assert list(report["sections"]) == [
        "Executive Summary", "Audit Scope", "Decision Statistics", "Compliance Findings", "Risk Assessment",
        "Anomaly Analysis", "Journal Integrity", "OpenTelemetry Metrics", "Human Oversight", "Recommendations", "Limitations"]
    assert report_center.to_pdf(report).startswith(b"%PDF")
    assert audit.metrics()["coverage"] == 1.0
