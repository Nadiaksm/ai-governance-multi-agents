"""Registre chaîné générique (interventions des agents et des humains, empreintes des audits).

Même principe que le journal des décisions : chaque enregistrement contient le hash du précédent,
et une ancre (nombre d'enregistrements + dernier hash) détecte la troncature."""
import hashlib
import json
import os
from datetime import datetime, timezone

from gov.journal import GENESIS, anchor_path_for, canonical


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _hash(prev: str, record: dict) -> str:
    body = {k: v for k, v in record.items() if k not in ("hash", "prev_hash")}
    return hashlib.sha256((prev + canonical(body)).encode("utf-8")).hexdigest()


def read(path: str):
    """(enregistrements lisibles, nombre de lignes illisibles)."""
    records, bad = [], 0
    if not os.path.exists(path):
        return records, bad
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                assert isinstance(r, dict) and {"seq", "recorded_at", "type", "data", "prev_hash", "hash"} <= set(r)
                records.append(r)
            except (ValueError, AssertionError):
                bad += 1
    return records, bad


def append(path: str, kind: str, data: dict) -> dict:
    records, bad = read(path)
    if bad:
        raise ValueError(f"registre corrompu, écriture refusée : {path}")
    record = {"seq": len(records), "recorded_at": now_iso(), "type": kind,
              "data": json.loads(canonical(data)), "prev_hash": records[-1]["hash"] if records else GENESIS}
    record["hash"] = _hash(record["prev_hash"], record)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(canonical(record) + "\n")
    with open(anchor_path_for(path), "w", encoding="utf-8") as f:
        json.dump({"count": record["seq"] + 1, "last_hash": record["hash"]}, f)
    return record


def verify(path: str) -> dict:
    """{ok, reason}. Un registre jamais écrit est valide et vide."""
    anchor = anchor_path_for(path)
    if not os.path.exists(path):
        if os.path.exists(anchor):
            return {"ok": False, "reason": "registre supprimé (l'ancre existe encore)"}
        return {"ok": True, "reason": "registre vide"}
    records, bad = read(path)
    if bad:
        return {"ok": False, "reason": f"registre corrompu : {bad} ligne(s) illisible(s)"}
    prev = GENESIS
    for i, r in enumerate(records):
        if r["seq"] != i or r["prev_hash"] != prev or _hash(prev, r) != r["hash"]:
            return {"ok": False, "reason": f"rupture de la chaîne à l'enregistrement {i}"}
        prev = r["hash"]
    try:
        with open(anchor, encoding="utf-8") as f:
            a = json.load(f)
        count, last = a["count"], a["last_hash"]
    except (OSError, ValueError, KeyError, TypeError):
        return {"ok": False, "reason": "ancre absente ou illisible"}
    if count != len(records) or last != prev:
        return {"ok": False, "reason": f"registre différent de l'ancre ({len(records)} enregistrements au lieu de {count})"}
    return {"ok": True, "reason": "chaîne et ancre valides"}
