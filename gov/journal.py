"""Journaliseur : journal append-only chaîné SHA-256, span_id par entrée, ancre anti-troncature."""
import hashlib
import json
import os
from datetime import datetime, timezone

GENESIS = "0" * 64


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


HASHED = ("seq", "recorded_at", "trace_id", "span_id", "decision")


def compute_hash(prev_hash: str, entry: dict) -> str:
    """Couvre la décision ET ses métadonnées (numéro, horodatage d'enregistrement, identifiants de trace).
    Format incompatible avec les journaux de la version initiale, qui ne hachaient que la décision."""
    body = {k: entry.get(k) for k in HASHED}
    return hashlib.sha256((prev_hash + canonical(body)).encode("utf-8")).hexdigest()


def _safe_float(v, default=-1.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def anchor_path_for(path: str) -> str:
    return os.path.splitext(path)[0] + ".anchor.json"


class Journaliseur:
    name = "journaliseur"

    def __init__(self, tracer, path: str):
        self.tracer = tracer
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path):
            raise FileExistsError(f"journal existant, écrasement refusé : {path}")
        open(path, "a").close()
        self.prev = GENESIS
        self.seq = 0

    def log(self, decision: dict) -> dict:
        with self.tracer.start_as_current_span("algorithmic_decision") as span:
            ctx = span.get_span_context()
            entry = {
                "seq": self.seq,
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "decision": decision,
                "prev_hash": self.prev,
                "trace_id": format(ctx.trace_id, "032x"),
                "span_id": format(ctx.span_id, "016x"),
            }
            h = entry["hash"] = compute_hash(self.prev, entry)
            span.set_attribute("decision.id", str(decision.get("decision_id", "?")))
            span.set_attribute("decision.agent", str(decision.get("agent", "?")))
            span.set_attribute("decision.outcome", str(decision.get("outcome")))
            span.set_attribute("decision.confidence", _safe_float(decision.get("confidence")))
            span.set_attribute("decision.risk_level", str(decision.get("risk_level")))
            span.set_attribute("audit.hash", h)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(canonical(entry) + "\n")
            self.prev, self.seq = h, self.seq + 1
            return entry

    def seal(self):
        """Écrit l'ancre (nombre d'entrées + dernier hash) pour détecter la troncature.
        En production, l'ancre doit être stockée hors du journal (WORM, signature, service tiers)."""
        with open(anchor_path_for(self.path), "w", encoding="utf-8") as f:
            json.dump({"count": self.seq, "last_hash": self.prev}, f)


def _parse_line(line: str):
    """Entrée du journal, ou None si la ligne est illisible ou mal formée."""
    try:
        e = json.loads(line)
    except ValueError:
        return None
    if not (isinstance(e, dict) and type(e.get("seq")) is int and isinstance(e.get("decision"), dict)
            and all(isinstance(e.get(k), str) for k in ("prev_hash", "hash", "recorded_at", "trace_id", "span_id"))):
        return None
    return e


def _parse_journal(path: str):
    """Retourne (entrées lisibles, numéros des lignes illisibles à partir de 1)."""
    entries, bad_lines = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, 1):
            if not line.strip():
                continue
            e = _parse_line(line)
            if e is None:
                bad_lines.append(number)
            else:
                entries.append(e)
    return entries, bad_lines


def read_journal(path: str) -> list:
    """Entrées lisibles uniquement : les lignes corrompues sont signalées par verify_with_anchor."""
    return _parse_journal(path)[0]


def verify_chain(path: str):
    """Retourne (ok, seq_premiere_anomalie | None). Une ligne illisible rompt la chaîne."""
    entries, bad_lines = _parse_journal(path)
    prev = GENESIS
    for e in entries:
        if e["prev_hash"] != prev or compute_hash(prev, e) != e["hash"]:
            return False, e["seq"]
        prev = e["hash"]
    if bad_lines:
        return False, bad_lines[0] - 1
    return True, None


def _read_anchor(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError):
        return None
    if not (isinstance(a, dict) and type(a.get("count")) is int and isinstance(a.get("last_hash"), str)):
        return None
    return a


def verify_with_anchor(path: str) -> dict:
    """Vérifie la chaîne ET l'ancre. Retourne {ok, bad_seq, reason}.
    Une ancre absente ou illisible est un échec : la troncature ne serait plus détectable."""
    if not os.path.exists(path):
        return {"ok": False, "bad_seq": 0, "reason": "journal absent"}
    entries, bad_lines = _parse_journal(path)
    if bad_lines:
        return {"ok": False, "bad_seq": bad_lines[0] - 1,
                "reason": f"journal corrompu : {len(bad_lines)} ligne(s) illisible(s), la première à la ligne {bad_lines[0]}"}
    ok, bad = verify_chain(path)
    if not ok:
        return {"ok": False, "bad_seq": bad, "reason": f"rupture de la chaîne de hachage à l'entrée seq {bad}"}
    ap = anchor_path_for(path)
    if not os.path.exists(ap):
        return {"ok": False, "bad_seq": None, "reason": "ancre absente : troncature impossible à exclure"}
    a = _read_anchor(ap)
    if a is None:
        return {"ok": False, "bad_seq": None, "reason": "ancre illisible : troncature impossible à exclure"}
    if len(entries) < a["count"]:
        return {"ok": False, "bad_seq": len(entries),
                "reason": f"troncature : {len(entries)} entrées présentes au lieu de {a['count']}"}
    last = entries[-1]["hash"] if entries else GENESIS
    if last != a["last_hash"]:
        return {"ok": False, "bad_seq": entries[-1]["seq"] if entries else 0, "reason": "dernier hash différent de l'ancre"}
    return {"ok": True, "bad_seq": None, "reason": "chaîne et ancre valides"}
