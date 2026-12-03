"""Comportements inhabituels des agents de gouvernance eux-mêmes (évalués en fin d'audit)."""
import json
from collections import Counter

MAX_SAME_CALL = 4


def alerts(st) -> list:
    out = []

    def add(severity, description, recommendation):
        out.append({"id": f"AGT-{len(out) + 1:02d}", "severite": severity, "description": description,
                    "recommandation": recommendation})

    for b in st.blocked:
        add("haute", f"{b['agent']} a demandé l'outil non autorisé {b['outil']}.",
            "Vérifier les instructions et le modèle de l'agent ; contrôler les entrées susceptibles de l'avoir détourné.")
    for e in st.errors:
        add("haute", f"Échec de {e['agent']} : {e['erreur'][:200]}", "Corriger la cause puis relancer un audit complet.")
    for s in st.steps:
        if s.get("erreur_llm"):
            add("moyenne", f"{s['titre']} : repli en mode règles après une erreur du LLM ({s['erreur_llm'][:120]}).",
                "Vérifier le serveur Ollama et le modèle.")
        calls = Counter((t["outil"], json.dumps(t["args"], sort_keys=True, default=str)) for t in s["tools"])
        for (tool, _), c in calls.items():
            if c > MAX_SAME_CALL:
                add("moyenne", f"{s['titre']} a répété {c} fois le même appel à {tool}.", "Vérifier une boucle du modèle.")
    if st.summary_problems:
        add("moyenne", "Résumé du LLM écarté : " + " ; ".join(st.summary_problems),
            "Relire les instructions du Rédacteur ou changer de modèle.")
    return out
