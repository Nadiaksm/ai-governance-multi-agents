"""Régénère les exemples de livrables/exemples/ : python scripts/generer_exemples.py"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)  # chemins relatifs : aucun chemin personnel dans les exemples

from gov.pdf import markdown_to_pdf  # noqa: E402
from gov.scenarios import build_scenario  # noqa: E402
from main import run  # noqa: E402

BASE = os.path.join("livrables", "exemples")

for name in ("incident_complet", "nominal", "falsification_journal"):
    out = os.path.join(BASE, name)
    shutil.rmtree(out, ignore_errors=True)  # uniquement les dossiers produits par ce script
    decisions, tamper = build_scenario(name, 200, 42)
    r = run(decisions=decisions, tamper=tamper, out=out)
    with open(os.path.join(out, "decisions.json"), "w", encoding="utf-8") as f:
        json.dump(decisions, f, ensure_ascii=False, indent=1)
    with open(r["report"], encoding="utf-8") as f, open(os.path.join(out, "rapport_gouvernance.pdf"), "wb") as pdf:
        pdf.write(markdown_to_pdf(f.read()))
    print(name, "->", out)
