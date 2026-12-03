"""Rédacteur-Documentation : rapport d'audit Markdown (Art. 11/12 AI Act, NIST AI RMF)."""
import os
from collections import Counter

NIST_MAP = [
    ("GOVERN", "Politiques, rôles et supervision humaine", "TR-03, TR-06"),
    ("MAP", "Contexte, classification des risques, données", "TR-05, TR-06"),
    ("MEASURE", "Exactitude, explicabilité, transparence", "TR-01, TR-02, TR-04"),
    ("MANAGE", "Surveillance post-déploiement, réponse aux incidents", "Détecteur-Anomalies, journal chaîné, recommandations"),
]


def cell(v) -> str:
    """Texte inséré dans une cellule de tableau Markdown."""
    return str(v).replace("|", "\\|").replace("\n", " ")


def table(headers, rows) -> list:
    return ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers),
            *("| " + " | ".join(cell(v) for v in row) + " |" for row in rows)]


def integrity_label(st) -> str:
    if not st.verified:
        return "NON VÉRIFIÉE"
    return "VALIDE" if st.chain.get("ok") else "COMPROMISE"


def default_summary(st) -> str:
    n = len(st.entries)
    if not st.verified:
        chain = "d'intégrité non vérifiée"
    else:
        chain = "intègre" if st.chain.get("ok") else f"COMPROMIS ({st.chain.get('reason')})"
    v = f"{len(st.comp['findings'])} non-conformités" if st.comp else "conformité non contrôlée"
    a = f"{len(st.anomalies)} anomalies" if st.detected else "anomalies non recherchées"
    s = f"L'audit porte sur {n} décisions. Le journal est {chain}. Résultats : {v}, {a}."
    crit = [r for r in st.recos if r["priorite"] in ("P0", "P1")]
    if crit:
        s += f" {len(crit)} actions correctives prioritaires (P0/P1) sont recommandées."
    elif not st.has_issues and not st.errors:
        s += " Aucune action corrective n'est requise."
    return s


class RedacteurDocumentation:
    name = "redacteur_documentation"

    def __init__(self, tracer):
        self.tracer = tracer

    def write(self, out_dir, st):
        from gov.agents import AGENTS, MISSIONS, agent_card  # import tardif (agents -> tools -> docs)
        with self.tracer.start_as_current_span("engine.redacteur_documentation") as span:
            entries, comp, anomalies = st.entries, st.comp, st.anomalies
            ch = st.chain
            L = ["# Rapport de gouvernance et de traçabilité des décisions algorithmiques", ""]
            if st.errors:
                L += ["> **AUDIT INCOMPLET** : au moins un agent a échoué (voir « Erreurs et actions bloquées »).", ""]
            L += ["## Résumé exécutif", "", st.summary or default_summary(st), ""]
            first = entries[0]["decision"].get("timestamp", "?") if entries else "?"
            last = entries[-1]["decision"].get("timestamp", "?") if entries else "?"
            models = sorted({str(e["decision"].get("model_version", "?")) for e in entries})
            L += [f"- Décisions auditées : **{len(entries)}**",
                  f"- Période : {first} -> {last}",
                  f"- Modèle(s) : {', '.join(models)}",
                  f"- Intégrité du journal : **{integrity_label(st)}** ({ch.get('reason', 'vérification non exécutée')})",
                  f"- Non-conformités : **{len(comp['findings']) if comp else 'non contrôlées'}** | "
                  f"Anomalies : **{len(anomalies) if st.detected else 'non recherchées'}**", ""]
            L += ["## 1. Orchestration des agents", ""]
            L += table(["#", "Agent", "Mission", "Mode", "Routage", "Justification"],
                       [[s["ordre"], s["titre"], s["mission_titre"], s["mode"], s["routage"], s["raison"]] for s in st.steps])
            if st.skipped:
                L.append("")
                L.append("Missions non exécutées : " + ", ".join(MISSIONS[m].titre for m in st.skipped) + ".")
            for note in st.notes:
                L.append(f"\n> Note de simulation : {note}")
            if st.errors or st.blocked:
                L += ["", "### Erreurs et actions bloquées", ""]
                L += [f"- Échec de l'agent {e['agent']} : {e['erreur']}" for e in st.errors]
                L += [f"- Appel bloqué : l'agent {b['agent']} a demandé l'outil non autorisé `{b['outil']}`" for b in st.blocked]
            L += ["", "### Les agents", ""]
            L += table(["Agent", "Rôle", "Objectif", "Outils"],
                       [[c["titre"], c["role"], c["objectif"], ", ".join(c["outils"])] for c in map(agent_card, AGENTS)])
            L += ["", "### Échanges entre agents", ""]
            L += table(["#", "De", "À", "Type", "Mission"],
                       [[m["ordre"], m["expediteur"], m["destinataire"], m["type"], MISSIONS[m["mission"]].titre] for m in st.messages])
            if st.schema_issues:
                L += ["", f"### Écarts de schéma des décisions reçues ({len(st.schema_issues)}, 10 premiers)", ""]
                L += table(["Décision", "Champ", "Problème"],
                           [[i["decision_id"], i["champ"], i["probleme"]] for i in st.schema_issues[:10]])
            L += ["", "## 2. Conformité par règle", "", "| Règle | Intitulé | AI Act | NIST AI RMF | Conformes | Taux |", "|---|---|---|---|---|---|"]
            for r in (comp["rules"] if comp else []):
                s = comp["stats"][r.id]
                tot = s["pass"] + s["fail"]
                rate = f"{s['pass'] / tot:.1%}" if tot else "n/a"
                L.append(f"| {r.id} | {r.title} | {r.ai_act} | {r.nist} | {s['pass']}/{tot} | {rate} |")
            L += ["", "### Non-conformités (10 premières)", ""]
            for f in (comp["findings"][:10] if comp else []):
                L.append(f"- `{f['rule']}` seq {f['seq']} ({f['decision_id']}) : {f['detail']}")
            if not comp:
                L.append("- Contrôle de conformité non exécuté.")
            elif not comp["findings"]:
                L.append("- Aucune.")
            L += ["", "## 3. Anomalies détectées", ""]
            rows = [[a.id, a.seq if a.seq >= 0 else "-", a.kind, a.severity, a.detail] for a in anomalies]
            L += table(["ID", "Entrée (seq)", "Type", "Gravité", "Détail"],
                       rows or [["-", "-", "-", "-", "Aucune" if st.detected else "Détection non exécutée"]])
            c = Counter(a.kind for a in anomalies)
            if anomalies:
                L += ["", "### Description et recommandation par type", ""]
                firsts = {a.kind: a for a in anomalies}
                L += table(["Type", "Description", "Recommandation"],
                           [[k, a.description, a.recommendation] for k, a in firsts.items()])
            if st.agent_alerts:
                L += ["", "### Comportements inhabituels des agents de gouvernance", ""]
                L += table(["ID", "Gravité", "Constat", "Recommandation"],
                           [[x["id"], x["severite"], x["description"], x["recommandation"]] for x in st.agent_alerts])
            L += ["", "Synthèse : " + (", ".join(f"{k} x{v}" for k, v in c.items()) or ("RAS" if st.detected else "non disponible")), ""]
            L += ["## 4. Inspection de décisions (span_id)", ""]
            if st.inspections:
                L += ["| decision_id | span_id | Violations | Anomalies | Hash recalculé |", "|---|---|---|---|---|"]
                for i in st.inspections:
                    L.append(f"| {cell(i['decision_id'])} | `{i['span_id']}` | {', '.join(i['violations']) or '-'} | "
                             f"{', '.join(a['type'] for a in i['anomalies']) or '-'} | {'OK' if i['integrite']['hash_recalcule_ok'] else 'KO'} |")
            else:
                L.append("Aucune inspection réalisée." if st.errors else "Aucune inspection nécessaire.")
            L += ["", "## 5. Recommandations correctives", ""]
            if st.recos:
                L += ["| ID | Priorité | Déclencheur | Action | Responsable | Délai | Décisions | Références |", "|---|---|---|---|---|---|---|---|"]
                for r in st.recos:
                    L.append(f"| {r['id']} | {r['priorite']} {r['niveau']} | {r['declencheur']} | {r['action']} | "
                             f"{r['proprietaire']} | {r['delai_jours']} j | {r['nb_decisions']} | {r['references']} |")
            else:
                L.append("Non déterminé : audit incomplet." if st.errors else "Aucune action corrective requise.")
            L += ["", "### Décisions nécessitant une intervention humaine", ""]
            if st.review:
                L += [f"{len(st.review)} élément(s) à examiner (30 premiers ci-dessous).", ""]
                L += table(["N°", "Priorité", "Décision", "Entrée", "Motifs"],
                           [[q["item"], q["priorite"], q["decision_id"], q["seq"], " ; ".join(q["motifs"])] for q in st.review[:30]])
            else:
                L.append("Non déterminé : audit incomplet." if st.errors else "Aucune.")
            L += ["", "## 6. Alignement NIST AI RMF", "", "| Fonction | Objet | Couverture |", "|---|---|---|"]
            L += [f"| {a} | {b} | {c_} |" for a, b, c_ in NIST_MAP]
            L += ["", "## 7. Traçabilité technique", "",
                  "- Chaque décision = 1 span OpenTelemetry (`traces.jsonl`) relié à son entrée du journal par `trace_id` et `span_id`.",
                  "- Chaque agent, chaque outil et chaque décision de routage du superviseur génère aussi un span.",
                  "- Journal `journal.jsonl` : SHA-256 chaîné + ancre (`journal.anchor.json`) contre la troncature.",
                  "- Interventions des agents : registre chaîné `agents.jsonl`. Interventions humaines : registre chaîné du dossier de données.",
                  "- Données personnelles : seules des empreintes (`inputs_hash`) sont journalisées.", "",
                  "## 8. Limites", "",
                  "Mapping réglementaire indicatif, à valider par un juriste ; il ne vaut pas certification.",
                  "",
                  "Le chaînage détecte les modifications partielles, pas un attaquant capable de réécrire à la fois le journal "
                  "et son ancre (et le registre). En production : signer l'ancre avec une clé détenue ailleurs, ou la déposer "
                  "dans un stockage externe en écriture unique (WORM, service d'horodatage tiers).",
                  "",
                  "Le contrôle des résumés rédigés par un LLM est partiel : ils doivent être relus."]
            path = os.path.join(out_dir, "rapport_gouvernance.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(L) + "\n")
            span.set_attribute("report.path", path)
            return path
