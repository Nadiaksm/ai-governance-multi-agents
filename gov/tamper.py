"""Simulation d'attaques sur le journal (pour démonstration et tests)."""
import json

from gov.journal import canonical

KINDS = ["modification", "suppression_fin", "suppression_milieu"]


def apply_tamper(path: str, kind: str, index: int = None):
    lines = open(path, encoding="utf-8").read().splitlines()
    k = len(lines)
    if k < 3:
        return
    if kind == "modification" and index is not None:
        i = max(0, min(index, k - 1))
        entry = json.loads(lines[i])  # le hash stocké est conservé : la modification doit être détectée
        entry["decision"]["outcome"] = "refus" if entry["decision"].get("outcome") == "accord" else "accord"
        lines[i] = canonical(entry)
    elif kind == "modification":
        i = min(50, k - 1)
        if '"outcome":"accord"' in lines[i]:
            lines[i] = lines[i].replace('"outcome":"accord"', '"outcome":"refus"')
        else:
            lines[i] = lines[i].replace('"outcome":"refus"', '"outcome":"accord"')
    elif kind == "suppression_fin":
        lines = lines[:-5] if k > 8 else lines[:-1]
    elif kind == "suppression_milieu":
        del lines[k // 3]
    else:
        raise ValueError(f"attaque inconnue: {kind}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
