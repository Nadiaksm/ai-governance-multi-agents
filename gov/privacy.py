"""Masquage des données personnelles repérables dans le texte libre.

Le journal conserve la décision telle que reçue (c'est la preuve, protégée par les droits d'accès) ;
le masquage s'applique à l'affichage dans l'interface. Détection par motifs : elle n'est pas exhaustive
(les noms et adresses postales ne sont pas reconnus)."""
import re

PATTERNS = (
    ("courriel", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b")),
    ("numéro de sécurité sociale", re.compile(r"\b[12]\s?\d{2}\s?(?:0[1-9]|1[0-2])\s?(?:\d{2}|2[AB])\s?\d{3}\s?\d{3}\s?\d{2}\b")),
    ("numéro de carte", re.compile(r"\b(?:\d[ -]?){12,18}\d\b")),
    ("téléphone", re.compile(r"(?<!\w)(?:\+\d{1,3}[ .-]?|0)[1-9](?:[ .-]?\d{2}){4}(?!\w)")),
)
# champs techniques dont les suites de chiffres ne sont pas des données personnelles
TECHNICAL = {"decision_id", "inputs_hash", "timestamp", "recorded_at", "model_version", "hash", "prev_hash",
             "span_id", "trace_id"}


def find(text) -> list:
    return [name for name, rx in PATTERNS if rx.search(str(text))]


def mask(text: str) -> str:
    for name, rx in PATTERNS:
        text = rx.sub(f"[{name} masqué]", text)
    return text


def mask_obj(obj, key=None):
    if isinstance(obj, dict):
        return {k: mask_obj(v, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_obj(v, key) for v in obj]
    if isinstance(obj, str) and key not in TECHNICAL:
        return mask(obj)
    return obj


def sensitive_fields(decision: dict) -> dict:
    """{champ de texte libre: types de données repérées}."""
    return {k: found for k, v in decision.items()
            if k not in TECHNICAL and isinstance(v, str) and (found := find(v))}
