"""Scénarios de démonstration prêts à l'emploi."""
from gov.demo_system import generate_decisions, ALL_INJECT

SCENARIOS = {
    "incident_complet": dict(
        label="Incident complet (tous les problèmes)",
        desc="Dérive du modèle, explications absentes, refus sans revue humaine, latence, sources manquantes.",
        inject=ALL_INJECT, tamper=None),
    "nominal": dict(
        label="Fonctionnement nominal",
        desc="Aucun incident : l'enquêteur et le correctif sont ignorés par le superviseur.",
        inject=(), tamper=None),
    "derive_modele": dict(
        label="Dérive du modèle",
        desc="Un nouveau modèle fait exploser le taux de refus.",
        inject=("drift",), tamper=None),
    "non_conformite_ai_act": dict(
        label="Non-conformités AI Act",
        desc="Refus à haut risque sans revue humaine (Art. 14), explications et sources manquantes.",
        inject=("oversight_many", "explain", "sources", "confidence"), tamper=None),
    "pic_latence": dict(
        label="Pics de latence",
        desc="Trois pics de latence à plus de 900 ms.",
        inject=("latency_many",), tamper=None),
    "doublons": dict(
        label="Décisions dupliquées",
        desc="Deux identifiants de décision sont réutilisés.",
        inject=("duplicates",), tamper=None),
    "horodatage_incoherent": dict(
        label="Horodatage incohérent",
        desc="Deux décisions sont antidatées.",
        inject=("timestamps",), tamper=None),
    "falsification_journal": dict(
        label="Falsification du journal",
        desc="Une décision est modifiée après coup : la chaîne de hachage est rompue.",
        inject=(), tamper="modification"),
    "troncature_journal": dict(
        label="Troncature du journal",
        desc="Les dernières entrées sont supprimées : détecté grâce à l'ancre.",
        inject=(), tamper="suppression_fin"),
}


def build_scenario(name: str, n: int = 200, seed: int = 42):
    sc = SCENARIOS[name]
    return generate_decisions(n, seed, inject=sc["inject"]), sc["tamper"]
