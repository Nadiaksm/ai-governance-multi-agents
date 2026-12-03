"""Point d'entrée : superviseur multi-agents (LLM Ollama optionnel) + CLI."""
import argparse
import os
import tempfile

from gov.agents import MISSIONS
from gov.demo_system import generate_decisions  # noqa: F401  (compat)
from gov.loader import load_decisions
from gov.scenarios import SCENARIOS, build_scenario
from gov.state import DEFAULT_CONFIG, State
from gov.store import Store
from gov.supervisor import Supervisor
from gov.tamper import KINDS
from gov.telemetry import init_tracing


def _simulate_failure(supervisor, mission):
    """Remplace les outils d'une mission par une panne : l'échec suit le chemin d'erreur réel de l'agent."""
    def broken(**_):
        raise RuntimeError("panne simulée par l'Audit Simulation Lab")

    agent = supervisor.agents[MISSIONS[mission].agent]
    for name in MISSIONS[mission].outils:
        agent.all_tools[name].fn = broken
    supervisor.st.notes.append(f"Panne simulée sur la mission : {MISSIONS[mission].titre}")


def run(n=200, out=None, falsifier=False, seed=42, scenario="incident_complet",
        decisions=None, tamper=None, llm=None, config=None, llm_scope=None, store=None,
        on_event=None, fail_mission=None, label=None):
    """store : persiste l'audit (dossier dédié sous store.root sauf si `out` est fourni).
    on_event : progression ; fail_mission : panne simulée des outils d'une mission ; label : nom enregistré."""
    if fail_mission is not None and fail_mission not in MISSIONS:
        raise ValueError(f"mission inconnue : {fail_mission}")
    imported = decisions is not None
    run_id = None
    if store is not None:
        run_id, run_dir = store.new_run_dir()
        out = out or run_dir
    elif out is None:
        os.makedirs("out", exist_ok=True)
        out = tempfile.mkdtemp(prefix="run_", dir="out")
    os.makedirs(out, exist_ok=True)
    journal = os.path.join(out, "journal.jsonl")
    if os.path.exists(journal) and os.path.getsize(journal):
        raise FileExistsError(f"{out} contient déjà un audit : choisissez un autre dossier (rien n'est écrasé)")
    if decisions is None:
        decisions, sc_tamper = build_scenario(scenario, n, seed)
        tamper = tamper or sc_tamper
    if tamper == "aucune":  # choix explicite : annule aussi l'attaque prévue par le scénario
        tamper, falsifier = None, False
    if falsifier and not tamper:
        tamper = "modification"
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    provider = init_tracing(out)
    tracer = provider.get_tracer("gouvernance")
    st = State(decisions=decisions, out_dir=out, tracer=tracer, config=cfg, tamper=tamper)
    with tracer.start_as_current_span("governance_pipeline") as sp:
        sp.set_attribute("llm.enabled", bool(llm is not None and llm.ok))
        supervisor = Supervisor(st, llm, llm_scope, on_event)
        if fail_mission:
            _simulate_failure(supervisor, fail_mission)
        supervisor.run()
    provider.shutdown()
    if store is not None:
        store.save_run(run_id, label or ("import" if imported else scenario), st)
    # None = contrôle non exécuté (agent en échec), à ne pas confondre avec "aucun problème"
    return dict(chain_ok=st.chain.get("ok") if st.verified else None, chain_bad=st.chain.get("bad_seq"), chain_reason=st.chain.get("reason"),
                violations=len(st.comp["findings"]) if st.comp else None,
                anomalies=len(st.anomalies) if st.detected else None, errors=st.errors, blocked=st.blocked, report=st.report_path,
                entries=st.entries, comp=st.comp, anomaly_list=st.anomalies, out=out,
                recos=st.recos, steps=st.steps, review=st.review, run_id=run_id, messages=st.messages, state=st)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Gouvernance et traçabilité des décisions algorithmiques (multi-agents)")
    ap.add_argument("--scenario", default="incident_complet", choices=list(SCENARIOS))
    ap.add_argument("--input", help="fichier .csv / .json / .jsonl de décisions réelles")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", help="dossier de sortie (défaut : un nouveau dossier sous <data>/runs)")
    ap.add_argument("--data", default="data", help="dossier de persistance (base SQLite, registre, exécutions)")
    ap.add_argument("--tamper", choices=KINDS, help="simule une attaque sur le journal")
    ap.add_argument("--falsifier", action="store_true", help="raccourci pour --tamper modification")
    ap.add_argument("--llm", action="store_true", help="utiliser Ollama (sinon mode règles)")
    ap.add_argument("--rapide", action="store_true", help="LLM uniquement pour le résumé final (beaucoup plus rapide)")
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--host", default="http://localhost:11434")
    a = ap.parse_args()
    llm = None
    if a.llm:
        from gov.llm import OllamaClient
        llm = OllamaClient(a.model, a.host)
        print("LLM :", "OK" if llm.ok else "indisponible -> mode règles", "|", llm.status)
    decs = None
    if a.input:
        decs, warns = load_decisions(a.input)
        print(f"{len(decs)} décisions importées.", *warns, sep="\n  ")
    r = run(a.n, a.out, a.falsifier, scenario=a.scenario, decisions=decs, tamper=a.tamper, llm=llm, llm_scope={"redacteur"} if a.rapide else None, store=Store(a.data))
    print("\nOrchestration :")
    for s in r["steps"]:
        print(f"  {s['ordre']}. {s['titre']:<24} {s['mission_titre']:<28} [{s['mode']}] {s['resume']}")
    if r["state"].skipped:
        print("  (missions ignorées :", ", ".join(MISSIONS[m].titre for m in r["state"].skipped) + ")")
    for e in r["errors"]:
        print(f"  ÉCHEC {e['agent']} : {e['erreur']}")
    for b in r["blocked"]:
        print(f"  BLOQUÉ {b['agent']} : outil {b['outil']}")
    print(f"\nChaîne valide: {r['chain_ok']} | Non-conformités: {r['violations']} | Anomalies: {r['anomalies']} | Recommandations: {len(r['recos'])}")
    print(f"Décisions à examiner par un humain : {len(r['review'])} (audit {r['run_id']})")
    print("Rapport:", r["report"])
