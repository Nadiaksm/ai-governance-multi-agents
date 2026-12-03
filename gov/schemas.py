"""Schémas Pydantic : décisions auditées, résultats d'outils et messages échangés entre agents.

Les décisions auditées ne sont jamais rejetées ni corrigées : un écart de schéma est un constat d'audit,
et c'est la décision telle qu'elle a été reçue qui est journalisée."""
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Decision(BaseModel):
    """Forme attendue d'une décision algorithmique."""
    model_config = ConfigDict(extra="allow", strict=True, protected_namespaces=())

    decision_id: str = Field(min_length=1)
    timestamp: str = Field(min_length=1)
    agent: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    inputs_hash: str = Field(min_length=1)
    data_sources: list[str]
    risk_level: Literal["minimal", "limited", "high"]
    outcome: Literal["accord", "refus"]
    confidence: float = Field(ge=0, le=1)
    latency_ms: Optional[float] = Field(default=None, ge=0)
    explanation: str = ""
    human_review: Literal["done", "none", "pending"] = "none"


def validate_decisions(decisions: list) -> list:
    """Liste des écarts de schéma : {position, decision_id, champ, probleme}."""
    issues = []
    for pos, d in enumerate(decisions):
        try:
            Decision.model_validate(d)
        except ValidationError as e:
            did = d.get("decision_id") if isinstance(d, dict) else None
            for err in e.errors():
                issues.append({"position": pos, "decision_id": did,
                               "champ": ".".join(str(x) for x in err["loc"]) or "(décision)", "probleme": err["msg"]})
    return issues


# --- Données échangées entre agents ---
class Finding(BaseModel):
    rule: str
    decision_id: Any = None
    seq: int
    detail: str


class AnomalyData(BaseModel):
    kind: str
    seq: int
    severity: Literal["critique", "haute", "moyenne", "faible"]
    detail: str
    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)


class Recommendation(BaseModel):
    id: str
    priorite: Literal["P0", "P1", "P2", "P3"]
    niveau: str
    declencheur: str
    action: str
    proprietaire: str
    delai_jours: int
    references: str
    nb_decisions: int
    exemples: list


class Result(BaseModel):
    model_config = ConfigDict(extra="allow")


class JournalResult(Result):
    decisions_journalisees: int
    dernier_hash: str
    ecarts_schema: int


class ChainResult(Result):
    integrite_ok: bool
    raison: str
    entrees: int


class ComplianceResult(Result):
    decisions: int
    non_conformites: int
    par_regle: dict[str, int]


class AnomalyResult(Result):
    anomalies: int
    par_type: dict[str, int]
    par_severite: dict[str, int]


class CasesResult(Result):
    cas: list[dict]


class InspectionResult(Result):
    found: Optional[bool] = None


class RecommendationResult(Result):
    nb: int
    par_priorite: dict[str, int]
    top: list[str]


class ReportResult(Result):
    rapport: str


# --- Messages ---
class Message(BaseModel):
    ordre: int
    expediteur: str
    destinataire: str
    type: Literal["tache", "transmission", "resultat"]
    mission: str
    contenu: dict


class RouteChoice(BaseModel):
    next: str
    reason: str = ""
