"""Registre des pages : clé -> (titre, catégorie, icône, fonction)."""
import streamlit as st

from ui.views import governance, observability, overview, reporting

PAGES = {
    "dashboard": ("Executive Dashboard", "Overview", "dashboard", overview.dashboard),
    "architecture": ("Multi-Agent Architecture", "Overview", "hub", overview.architecture),
    "decisions": ("Decision Explorer", "Governance", "table_view", governance.decisions),
    "compliance": ("Compliance Center", "Governance", "verified_user", governance.compliance),
    "risk": ("Risk Management", "Governance", "warning", governance.risk),
    "oversight": ("Human Oversight", "Governance", "person_check", governance.oversight),
    "telemetry": ("OpenTelemetry Explorer", "Observability", "waterfall_chart", observability.telemetry),
    "activity": ("Agent Activity", "Observability", "smart_toy", observability.activity),
    "anomalies": ("Anomaly Detection", "Observability", "crisis_alert", observability.anomalies),
    "trail": ("Audit Trail", "Observability", "link", observability.trail),
    "lab": ("Audit Simulation Lab", "Demonstration", "science", reporting.lab),
    "reports": ("Audit Reports", "Reporting", "description", reporting.reports),
    "history": ("Audit History", "Reporting", "history", reporting.history),
    "settings": ("System Settings", "Reporting", "settings", reporting.settings),
}
NEEDS_NO_AUDIT = {"lab", "history", "settings", "oversight"}
