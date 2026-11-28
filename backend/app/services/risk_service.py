"""Configurable, explainable, rule-based risk scoring."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.screening import RiskRule

DEFAULT_RULES = {
    "sanctions_match": (
        "Sanctions match",
        100,
        "Critical: confirmed mock sanctions match",
    ),
    "sanctions_potential": (
        "Potential sanctions match",
        55,
        "Name similarity needs verification",
    ),
    "pep_match": ("PEP match", 45, "Politically exposed person: elevated risk"),
    "pep_potential": ("Potential PEP match", 25, "Name similarity to a PEP entry"),
    "duplicate_applicant": (
        "Duplicate applicant",
        40,
        "Same national ID on another application",
    ),
    "suspicious_funds": (
        "Suspicious source of funds",
        30,
        "Unverified source or implausible income",
    ),
    "invalid_nid": ("Invalid national ID", 30, "ID missing or wrong format"),
    "missing_info": ("Missing information", 25, "Required fields or documents absent"),
    "doc_mismatch": (
        "Document does not match entered data",
        60,
        "OCR: NID number or date of birth on the uploaded NID copy differs from what was typed",
    ),
    "doc_unverified": (
        "Document could not be verified",
        30,
        "OCR could not read the NID number or date of birth from the NID copy",
    ),
    "underage": ("Below minimum age", 100, "Applicant is not eligible"),
    "threshold_medium": ("Medium risk threshold", 25, "Score at or above → Medium"),
    "threshold_high": ("High risk threshold", 60, "Score at or above → High"),
}
CRITICAL = {"sanctions_match", "underage"}
COMPLIANCE_FACTORS = {
    "sanctions_match",
    "sanctions_potential",
    "pep_match",
    "pep_potential",
    "doc_mismatch",
    "doc_unverified",
}


def load_rules(db: Session) -> dict[str, tuple[int, bool, str]]:
    rules = {k: (v[1], True, v[0]) for k, v in DEFAULT_RULES.items()}
    for r in db.scalars(select(RiskRule)):
        rules[r.key] = (r.points, r.enabled, r.label)
    return rules


def assess(db: Session, screening: dict) -> dict:
    rules = load_rules(db)
    factors, score = [], 0
    for c in screening["checks"]:
        key = c["factor"]
        if not key or key not in rules or not rules[key][1]:
            continue
        pts, _, label = rules[key]
        factors.append(
            {"key": key, "label": label, "points": pts, "explanation": c["detail"]}
        )
        score += pts
    score = min(score, 100)
    keys = {f["key"] for f in factors}
    medium, high = rules["threshold_medium"][0], rules["threshold_high"][0]
    level = "high" if score >= high else "medium" if score >= medium else "low"
    critical = bool(keys & CRITICAL)
    if critical:
        level = "high"
    route = "compliance" if level == "high" or keys & COMPLIANCE_FACTORS else "reviewer"
    if "underage" in keys:
        path = "Ineligible: reviewer should reject (below minimum age)"
    elif route == "compliance":
        path = "Compliance approval required"
    elif level == "medium":
        path = "Enhanced due diligence by Reviewer"
    else:
        path = "Standard review by Reviewer"
    return {
        "score": score,
        "level": level,
        "critical": critical,
        "factors": factors,
        "route": route,
        "recommended_path": path,
    }
