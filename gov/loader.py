"""Import CSV / JSON / JSONL de décisions réelles, avec normalisation et avertissements."""
import csv
import io
import json
import os
import unicodedata

ALIASES = {
    "id": "decision_id", "identifiant": "decision_id", "decision_id": "decision_id",
    "date": "timestamp", "horodatage": "timestamp", "datetime": "timestamp", "timestamp": "timestamp",
    "agent": "agent", "agent_id": "agent",
    "modele": "model_version", "model": "model_version", "version_modele": "model_version", "model_version": "model_version",
    "hash_entrees": "inputs_hash", "inputs_hash": "inputs_hash", "empreinte_entrees": "inputs_hash",
    "sources": "data_sources", "sources_donnees": "data_sources", "data_sources": "data_sources",
    "risque": "risk_level", "niveau_risque": "risk_level", "risk_level": "risk_level",
    "resultat": "outcome", "decision": "outcome", "outcome": "outcome",
    "score": "confidence", "confiance": "confidence", "confidence": "confidence",
    "latence": "latency_ms", "latence_ms": "latency_ms", "latency_ms": "latency_ms",
    "explication": "explanation", "explanation": "explanation",
    "revue_humaine": "human_review", "human_review": "human_review",
}
EXPECTED = ["decision_id", "timestamp", "agent", "model_version", "inputs_hash", "data_sources",
            "risk_level", "outcome", "confidence", "latency_ms", "explanation", "human_review"]
OUT_MAP = {"accord": "accord", "accepte": "accord", "approuve": "accord", "approved": "accord", "yes": "accord", "oui": "accord",
           "refus": "refus", "refuse": "refus", "rejected": "refus", "denied": "refus", "no": "refus", "non": "refus"}
REVIEW_MAP = {"done": "done", "oui": "done", "yes": "done", "true": "done", "1": "done", "fait": "done",
              "none": "none", "non": "none", "no": "none", "false": "none", "0": "none", "aucune": "none",
              "pending": "pending", "en_attente": "pending"}
MAX_ROWS = 20000


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().strip().lower()
    return s.replace(" ", "_").replace("-", "_")


def _to_float(v, field, i, warnings):
    if v in (None, ""):
        return None
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        warnings.append(f"ligne {i}: {field} non numérique ({v!r}) -> ignoré")
        return None
    if field == "confidence" and 1 < x <= 100:
        x /= 100
    return x


def _read_rows(raw: bytes, filename: str):
    text = raw.decode("utf-8-sig")
    ext = os.path.splitext(filename or "")[1].lower()
    if ext == ".json":
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("decisions") or data.get("data") or []
        return data
    if ext in (".jsonl", ".ndjson"):
        return [json.loads(l) for l in text.splitlines() if l.strip()]
    if ext == ".csv":
        first = text.splitlines()[0] if text.strip() else ""
        delim = ";" if first.count(";") > first.count(",") else ","
        return list(csv.DictReader(io.StringIO(text), delimiter=delim))
    raise ValueError("Format non supporté (utilisez .csv, .json ou .jsonl)")


def load_decisions(source, filename=None):
    """source : chemin, bytes ou objet fichier. Retourne (decisions, warnings)."""
    if isinstance(source, (str, os.PathLike)):
        filename = filename or str(source)
        raw = open(source, "rb").read()
    elif isinstance(source, bytes):
        raw = source
    else:
        raw = source.read()
        filename = filename or getattr(source, "name", "")
    rows = _read_rows(raw, filename)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Aucune décision trouvée dans le fichier")
    warnings = []
    if len(rows) > MAX_ROWS:
        warnings.append(f"{len(rows)} lignes : tronqué à {MAX_ROWS}")
        rows = rows[:MAX_ROWS]
    decisions, seen_cols = [], set()
    for i, row in enumerate(rows, 1):
        d = {}
        for k, v in row.items():
            tgt = ALIASES.get(_norm(k))
            if tgt:
                d[tgt] = v
                seen_cols.add(tgt)
        if not d.get("decision_id"):
            d["decision_id"] = f"IMP-{i:05d}"
        if "outcome" in d:
            d["outcome"] = OUT_MAP.get(_norm(d["outcome"]), d["outcome"])
        if "human_review" in d:
            d["human_review"] = REVIEW_MAP.get(_norm(d["human_review"]), d["human_review"])
        if "risk_level" in d:
            d["risk_level"] = _norm(d["risk_level"])
        for f in ("confidence", "latency_ms"):
            if f in d:
                d[f] = _to_float(d[f], f, i, warnings)
        if "data_sources" in d and isinstance(d["data_sources"], str):
            s = d["data_sources"].strip()
            if s.startswith("["):
                try:
                    d["data_sources"] = json.loads(s)
                except ValueError:
                    d["data_sources"] = [s]
            else:
                d["data_sources"] = [x.strip() for x in s.replace("|", ";").split(";") if x.strip()]
        decisions.append(d)
    missing = [c for c in EXPECTED if c not in seen_cols and c != "decision_id"]
    if missing:
        warnings.insert(0, f"Colonnes absentes : {', '.join(missing)} -> signalées comme non-conformités (Art. 12/13/14...)")
    warnings = warnings[:20]
    return decisions, warnings
