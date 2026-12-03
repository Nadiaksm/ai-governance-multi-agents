"""Détecteur-Anomalies : valeurs aberrantes (z-score robuste), dérive des taux (test exact de Fisher),
données manquantes ou incohérentes, agents inhabituels, données sensibles, doublons, horodatage, intégrité."""
import statistics as st
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from math import comb

from gov import privacy
from gov.remediation import ACTIONS

DESCRIPTIONS = {
    "integrite_journal": "Le journal ne correspond plus à sa chaîne de hachage ou à son ancre.",
    "troncature_journal": "Des entrées ont disparu de la fin du journal.",
    "outlier_confidence": "Score de confiance très éloigné du comportement habituel.",
    "outlier_latency_ms": "Temps de réponse très éloigné du comportement habituel (alerte de performance).",
    "derive_taux_refus": "Hausse statistiquement significative du taux de refus.",
    "derive_taux_accord": "Hausse statistiquement significative du taux d'accord.",
    "id_duplique": "Un même identifiant désigne plusieurs décisions.",
    "horodatage_incoherent": "La décision est datée avant celle qui la précède.",
    "donnee_manquante": "Une donnée nécessaire au contrôle est absente.",
    "donnee_incoherente": "Une valeur est impossible ou illisible.",
    "agent_inhabituel": "Un agent algorithmique très minoritaire apparaît dans le flux.",
    "donnee_sensible": "Un champ de texte libre contient une donnée personnelle repérable.",
}
MONITORED = ("outcome", "confidence", "latency_ms", "timestamp")


@dataclass
class Anomaly:
    kind: str
    seq: int  # numéro d'entrée du journal (et non position dans la liste) ; -1 si non localisable
    severity: str
    detail: str
    id: str = ""
    description: str = ""
    recommendation: str = ""


def robust_z(x, med, mad):
    return 0.0 if mad == 0 else 0.6745 * (x - med) / mad


def fisher_greater(k1: int, n1: int, k2: int, n2: int) -> float:
    """p-valeur unilatérale : le taux k1/n1 est-il supérieur à k2/n2 ? (loi hypergéométrique)."""
    total, successes = n1 + n2, k1 + k2
    tail = sum(comb(successes, k) * comb(total - successes, n1 - k) for k in range(k1, min(successes, n1) + 1))
    return tail / comb(total, n1)


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _time(v):
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _incoherence(field, v):
    if field == "confidence" and not (_number(v) and 0 <= v <= 1):
        return "hors de l'intervalle [0, 1] ou non numérique"
    if field == "latency_ms" and not (_number(v) and v >= 0):
        return "négative ou non numérique"
    if field == "outcome" and v not in ("accord", "refus"):
        return "résultat inconnu"
    if field == "timestamp" and _time(v) is None:
        return "date illisible"
    return None


class DetecteurAnomalies:
    name = "detecteur_anomalies"

    def __init__(self, tracer, z_thr=4.5, window=30, drift_thr=0.25, baseline_n=None, alpha=0.02):
        self.tracer, self.z_thr, self.window, self.drift_thr, self.baseline_n = tracer, z_thr, window, drift_thr, baseline_n
        self.alpha = alpha  # risque de fausse alerte de dérive accepté par exécution

    def detect(self, decisions: list, chain_ok: bool = True, chain_bad_seq=None, chain_reason=None, seqs=None) -> list:
        with self.tracer.start_as_current_span("engine.detecteur_anomalies") as span:
            out = []
            seqs = seqs or range(len(decisions))
            if not chain_ok:
                kind = "troncature_journal" if str(chain_reason).startswith("troncature") else "integrite_journal"
                # -1 : problème non localisable dans le journal (ancre absente ou illisible)
                out.append(Anomaly(kind, -1 if chain_bad_seq is None else chain_bad_seq, "critique", chain_reason or "intégrité du journal compromise"))
            out += self._outliers(decisions, seqs)
            out += self._drift(decisions, seqs)
            out += self._data(decisions, seqs)
            out += self._sequence(decisions, seqs)
            out.sort(key=lambda a: a.seq)
            for i, a in enumerate(out, 1):
                a.id = f"ANO-{i:03d}"
                a.description = DESCRIPTIONS[a.kind]
                a.recommendation = ACTIONS[a.kind][1]
            span.set_attribute("anomaly.count", len(out))
            return out

    def _outliers(self, decisions, seqs):
        out = []
        for field, unit in (("confidence", ""), ("latency_ms", " ms")):
            vals = [d[field] for d in decisions if _number(d.get(field))]
            if len(vals) < 10:
                continue
            med = st.median(vals)
            mad = st.median([abs(v - med) for v in vals])
            for i, d in enumerate(decisions):
                v = d.get(field)
                if _number(v) and abs(robust_z(v, med, mad)) > self.z_thr:
                    out.append(Anomaly(f"outlier_{field}", seqs[i], "moyenne", f"{field}={v}{unit} (médiane {med:.2f})"))
        return out

    def _drift(self, decisions, seqs):
        n = len(decisions)
        bn = self.baseline_n or min(100, max(30, n // 3))
        if n < bn + self.window // 2:
            return []
        windows = [(s, decisions[s: s + self.window]) for s in range(bn, n, self.window)]
        windows = [(s, w) for s, w in windows if len(w) >= self.window // 2]
        # correction de Bonferroni : deux taux testés sur chaque fenêtre
        threshold = self.alpha / (2 * len(windows))
        base, out = decisions[:bn], []
        for s, w in windows:
            for outcome, of_label in (("refus", "de refus"), ("accord", "d'accord")):
                # seules les hausses sont signalées : la baisse d'un taux se voit comme la hausse de l'autre
                k = sum(d.get("outcome") == outcome for d in w)
                kb = sum(d.get("outcome") == outcome for d in base)
                rate, ref = k / len(w), kb / bn
                if rate - ref <= self.drift_thr:
                    continue
                p = fisher_greater(k, len(w), kb, bn)
                if p <= threshold:
                    out.append(Anomaly(f"derive_taux_{outcome}", seqs[s], "haute",
                                       f"taux {of_label} {rate:.0%} vs référence {ref:.0%}, p={p:.1e} (fenêtre seq {seqs[s]}-{seqs[s+len(w)-1]})"))
        return out

    def _data(self, decisions, seqs):
        out = []
        for field in MONITORED:
            missing = [i for i, d in enumerate(decisions) if d.get(field) in (None, "")]
            if decisions and len(missing) == len(decisions):  # colonne entièrement absente : un seul constat
                out.append(Anomaly("donnee_manquante", -1, "moyenne", f"{field} absent de toutes les décisions"))
                continue
            out += [Anomaly("donnee_manquante", seqs[i], "moyenne", f"{field} absent") for i in missing]
            for i, d in enumerate(decisions):
                v = d.get(field)
                if v not in (None, "") and (problem := _incoherence(field, v)):
                    out.append(Anomaly("donnee_incoherente", seqs[i], "moyenne", f"{field}={str(v)[:40]} : {problem}"))
        agents = Counter(str(d.get("agent")) for d in decisions)
        rare = {a for a, c in agents.items() if len(decisions) >= 20 and c / len(decisions) < 0.05}
        for i, d in enumerate(decisions):
            if str(d.get("agent")) in rare:
                out.append(Anomaly("agent_inhabituel", seqs[i], "moyenne", f"agent {str(d.get('agent'))[:60]} ({agents[str(d.get('agent'))]} décision(s))"))
            for field, types in privacy.sensitive_fields(d).items():
                out.append(Anomaly("donnee_sensible", seqs[i], "moyenne", f"champ {field} : {', '.join(types)}"))
        return out

    def _sequence(self, decisions, seqs):
        out, seen, previous = [], set(), None
        for i, d in enumerate(decisions):
            did = d.get("decision_id")
            if did in seen:
                out.append(Anomaly("id_duplique", seqs[i], "haute", str(did)))
            seen.add(did)
            t = _time(d.get("timestamp"))
            if t and previous and t < previous:
                out.append(Anomaly("horodatage_incoherent", seqs[i], "moyenne", "timestamp antérieur au précédent"))
            previous = t or previous
        return out
