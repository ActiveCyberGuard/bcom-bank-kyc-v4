"""KYC / AML screening against MOCK datasets only (no real ID or sanctions databases)."""

import re
from datetime import date
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Applicant
from app.models.screening import WatchlistEntry
from app.security.crypto import blind_index
from app.services import ocr_service

PASSED, POTENTIAL, FLAGGED, MANUAL = (
    "PASSED",
    "POTENTIAL_MATCH",
    "FLAGGED",
    "MANUAL_REVIEW",
)
MIN_AGE = 18
VALID_NID_LENGTHS = (10, 13, 17)
REQUIRED_FIELDS = [
    "full_name",
    "date_of_birth",
    "gender",
    "nationality",
    "national_id",
    "email",
    "phone",
    "present_address",
    "permanent_address",
    "district",
    "postal_code",
    "account_type",
    "occupation",
    "source_of_funds",
    "monthly_income",
    "nominee_name",
    "nominee_relationship",
    "nominee_contact",
]
REQUIRED_DOCS = ["nid_copy", "photo", "address_proof"]
SUSPICIOUS_FUNDS = {"other_unverified"}
LOW_INCOME_OCCUPATIONS = ("student", "unemployed", "housewife")
LOW_INCOME_LIMIT = 150_000  # BDT / month, implausible for the occupations above
_TITLES = {"md", "mr", "mrs", "ms", "mst", "dr", "prof", "engr", "alhaj"}


def normalize_name(name: str) -> str:
    tokens = [
        t for t in re.sub(r"[^a-z\s]", " ", name.lower()).split() if t not in _TITLES
    ]
    return " ".join(sorted(tokens))


def name_score(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_name(a), normalize_name(b)).ratio()


def _age(dob: str | None) -> int | None:
    try:
        d = date.fromisoformat(dob or "")
    except ValueError:
        return None
    today = date.today()
    return today.year - d.year - ((today.month, today.day) < (d.month, d.day))


def _check(
    check: str, label: str, status: str, detail: str, factor: str | None = None
) -> dict:
    return {
        "check": check,
        "label": label,
        "status": status,
        "detail": detail,
        "factor": factor,
    }


def screen_watchlists(db: Session, pii: dict) -> dict:
    """Screen one person against the CURRENT sanctions and PEP lists (used at onboarding and before big transactions)."""
    out = {}
    for list_type in ("sanctions", "pep"):
        status, detail, kind = _watchlist(db, list_type, pii)
        out[list_type] = {"status": status, "detail": detail, "kind": kind}
    return out


def _watchlist(db: Session, list_type: str, pii: dict) -> tuple[str, str, str | None]:
    name, nid, dob = (
        pii.get("full_name") or "",
        pii.get("national_id"),
        pii.get("date_of_birth"),
    )
    best = (0.0, None)
    for e in db.scalars(
        select(WatchlistEntry).where(WatchlistEntry.list_type == list_type)
    ):
        if nid and e.national_id and nid == e.national_id:
            return (
                FLAGGED,
                f"National ID matches a mock {list_type} entry ({e.note or 'no note'})",
                "match",
            )
        score = name_score(name, e.name)
        if score >= 0.92 and (e.date_of_birth is None or e.date_of_birth == dob):
            return (
                FLAGGED,
                f"Name and date of birth match a mock {list_type} entry ({e.note or 'no note'})",
                "match",
            )
        if score > best[0]:
            best = (score, e)
    if best[1] is not None and best[0] >= 0.82:
        return (
            POTENTIAL,
            f"Name is {best[0]:.0%} similar to a mock {list_type} entry; manual verification needed",
            "potential",
        )
    return PASSED, f"No match in mock {list_type} dataset", None


def run_screening(
    db: Session, app: Applicant, pii: dict, doc_types: set[str], ocr: dict | None = None
) -> dict:
    checks: list[dict] = []

    for lt, label, prefix in (
        ("sanctions", "Sanctions / watchlist", "sanctions"),
        ("pep", "PEP screening", "pep"),
    ):
        status, detail, kind = _watchlist(db, lt, pii)
        checks.append(
            _check(lt, label, status, detail, f"{prefix}_{kind}" if kind else None)
        )

    nid = pii.get("national_id")
    dup = 0
    if nid:
        idx = blind_index(nid, "nid")
        dup = len(
            db.scalars(
                select(Applicant.id).where(
                    Applicant.nid_index == idx, Applicant.id != app.id
                )
            ).all()
        )
    checks.append(
        _check(
            "duplicate",
            "Duplicate applicant",
            FLAGGED if dup else PASSED,
            f"{dup} other application(s) share this national ID"
            if dup
            else "No duplicate found",
            "duplicate_applicant" if dup else None,
        )
    )

    if not nid:
        checks.append(
            _check(
                "nid_format",
                "National ID format",
                MANUAL,
                "National ID not provided",
                "invalid_nid",
            )
        )
    elif nid.isdigit() and len(nid) in VALID_NID_LENGTHS:
        checks.append(
            _check(
                "nid_format",
                "National ID format",
                PASSED,
                f"Valid {len(nid)}-digit format",
            )
        )
    else:
        checks.append(
            _check(
                "nid_format",
                "National ID format",
                FLAGGED,
                "Must be 10, 13 or 17 digits",
                "invalid_nid",
            )
        )

    age = _age(pii.get("date_of_birth"))
    if age is None:
        checks.append(
            _check(
                "age",
                "Minimum age eligibility",
                MANUAL,
                "Date of birth missing or invalid",
                "missing_info",
            )
        )
    elif age < MIN_AGE:
        checks.append(
            _check(
                "age",
                "Minimum age eligibility",
                FLAGGED,
                f"Applicant is {age}; minimum age is {MIN_AGE}",
                "underage",
            )
        )
    else:
        checks.append(
            _check(
                "age",
                "Minimum age eligibility",
                PASSED,
                f"Age {age} meets the minimum of {MIN_AGE}",
            )
        )

    missing = [f for f in REQUIRED_FIELDS if pii.get(f) in (None, "")] + [
        f"doc:{d}" for d in REQUIRED_DOCS if d not in doc_types
    ]
    checks.append(
        _check(
            "completeness",
            "Missing information",
            MANUAL if missing else PASSED,
            "Missing: " + ", ".join(missing)
            if missing
            else "All required fields and documents present",
            "missing_info" if missing else None,
        )
    )

    v = ocr_service.verdict(ocr or {"ocr_status": "MISSING"})
    if v["result"] == "missing":
        checks.append(
            _check(
                "document_ocr",
                "Document OCR cross-check",
                MANUAL,
                "No national ID document to cross-check",
            )
        )
    elif v["result"] == "match":
        checks.append(
            _check(
                "document_ocr",
                "Document OCR cross-check",
                PASSED,
                "National ID number and date of birth on the document match the entered values",
            )
        )
    elif v["result"] == "mismatch":
        checks.append(
            _check(
                "document_ocr",
                "Document OCR cross-check",
                FLAGGED,
                f"The {' and '.join(v['mismatched'])} on the uploaded document does not match the entered value. "
                "Manual document check by Compliance required",
                "doc_mismatch",
            )
        )
    else:
        checks.append(
            _check(
                "document_ocr",
                "Document OCR cross-check",
                MANUAL,
                f"Could not read the {' and '.join(v['unread'])} from the document (blurry, cropped or unsupported "
                "layout). Manual document check by Compliance required",
                "doc_unverified",
            )
        )

    income = pii.get("monthly_income") or 0
    occ = (pii.get("occupation") or "").lower()
    suspicious = pii.get("source_of_funds") in SUSPICIOUS_FUNDS or (
        any(o in occ for o in LOW_INCOME_OCCUPATIONS) and income > LOW_INCOME_LIMIT
    )
    checks.append(
        _check(
            "source_of_funds",
            "Source of funds",
            MANUAL if suspicious else PASSED,
            "Unverified source or income inconsistent with occupation"
            if suspicious
            else "Plausible and consistent",
            "suspicious_funds" if suspicious else None,
        )
    )

    order = [FLAGGED, POTENTIAL, MANUAL, PASSED]
    overall = next(s for s in order if any(c["status"] == s for c in checks))
    return {"overall": overall, "checks": checks}
