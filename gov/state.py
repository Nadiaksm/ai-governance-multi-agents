from dataclasses import dataclass, field
from typing import Any, Optional

DEFAULT_CONFIG = {"z_thr": 4.5, "drift_thr": 0.25, "conf_min": 0.55, "window": 30}


@dataclass
class State:
    decisions: list
    out_dir: str
    tracer: Any
    config: dict = field(default_factory=lambda: dict(DEFAULT_CONFIG))
    tamper: Optional[str] = None
    entries: list = field(default_factory=list)
    chain: dict = field(default_factory=dict)
    comp: Optional[dict] = None
    anomalies: list = field(default_factory=list)
    inspections: list = field(default_factory=list)
    recos: list = field(default_factory=list)
    report_path: Optional[str] = None
    summary: str = ""
    logged: bool = False
    verified: bool = False
    detected: bool = False
    investigated: bool = False
    remediated: bool = False
    done: set = field(default_factory=set)
    steps: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    errors: list = field(default_factory=list)   # agents en échec
    blocked: list = field(default_factory=list)  # appels d'outils non autorisés
    notes: list = field(default_factory=list)
    agent_alerts: list = field(default_factory=list)   # comportements inhabituels des agents
    summary_problems: list = field(default_factory=list)
    review: list = field(default_factory=list)         # décisions nécessitant une intervention humaine
    messages: list = field(default_factory=list)       # échanges entre agents
    schema_issues: list = field(default_factory=list)  # écarts de schéma des décisions reçues
    _span_index: Any = None

    @property
    def has_issues(self) -> bool:
        return bool((self.comp and self.comp["findings"]) or self.anomalies or not self.chain.get("ok", True))
