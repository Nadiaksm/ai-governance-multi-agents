"""Ajouts au backend pour l'interface : progression, panne simulée, injection configurable, falsification ciblée."""
from gov.journal import verify_with_anchor
from gov.simulation import INCIDENTS, ground_truth, simulate
from gov.tamper import apply_tamper
from main import run


def test_events_follow_the_real_steps(tmp_path):
    events = []
    result = run(60, str(tmp_path), on_event=events.append)
    assert [e["type"] for e in events] == ["debut", "fin"] * len(result["steps"])


def test_broken_callback_does_not_stop_the_audit(tmp_path):
    result = run(60, str(tmp_path), on_event=lambda e: 1 / 0)
    assert not result["errors"] and result["report"]


def test_simulated_failure_is_recorded(tmp_path):
    result = run(60, str(tmp_path), fail_mission="anomalies")
    assert result["anomalies"] is None
    assert "panne simulée" in result["errors"][0]["erreur"]


def test_injected_incidents_are_detected(tmp_path):
    decisions, injected = simulate(200, 42, 0.04, list(INCIDENTS))
    state = run(decisions=decisions, out=str(tmp_path))["state"]
    rows = ground_truth(injected, state.comp["findings"], state.anomalies)
    assert len(rows) == len(INCIDENTS)
    assert all(r["detectes"] > 0 for r in rows), rows


def test_zero_rate_injects_nothing():
    assert simulate(100, 1, 0, ["explication"])[1] == {}


def test_targeted_modification_breaks_the_chosen_entry(tmp_path):
    run(60, str(tmp_path))
    path = str(tmp_path / "journal.jsonl")
    apply_tamper(path, "modification", 7)
    assert verify_with_anchor(path)["bad_seq"] == 7
