import io
import json

import pytest
from sqlalchemy import select, text

from app.models.application import ApplicationDocument
from app.services import ocr_service as o
from tests.helpers import GOOD, PNG, decide, make_app, nid_doc, submit


def checks(d):
    return {c["check"]: c for c in d["screening"]["checks"]}


# ------------------------------------------------------------------ parsing
def test_find_nids_variants():
    assert o.find_nids("NID No: 1990 123 456 789") == ["1990123456789"]
    assert o.find_nids("NIDN0:1990123456789") == [
        "1990123456789"
    ]  # OCR garbled the label
    assert o.find_nids("ID NO: 199O123456789") == [
        "1990123456789"
    ]  # letter O read for zero
    assert o.find_nids("ID 4617820561") == ["4617820561"]  # 10-digit smart card
    assert (
        o.find_nids("Phone 01711223344\nDate 14 03 1990\nPIN 12345") == []
    )  # not NID-shaped
    assert o.find_nids("১৯৯০১২৩৪৫৬৭৮৯") == ["1990123456789"]  # Bangla digits


@pytest.mark.parametrize(
    "raw",
    [
        "Date of Birth: 14 Mar 1990",
        "DateofBirth:14Mar1990",
        "DOB 14/03/1990",
        "Born 1990-03-14",
        "Date of Birth\n14 March 1990",
        "জন্ম Date of Birth: ১৪ Mar ১৯৯০",
    ],
)
def test_find_dobs_variants(raw):
    assert o.find_dobs(raw) == ["1990-03-14"]


def test_birth_label_beats_other_dates():
    assert o.find_dobs("Date of Birth: 14 Mar 1990\nDate of Issue: 01 Jan 2020") == [
        "1990-03-14"
    ]
    assert o.find_dobs("Issued 01 Jan 2020\n32 Foo 1990") == [
        "2020-01-01"
    ]  # no label: any valid date
    assert o.find_dobs("Date of Birth: 31 Feb 1990") == []  # impossible date ignored


def test_nid_17_digit_equals_13_digit():
    assert o.nid_equal("1990123456789", "1990123456789")
    assert o.nid_equal("19901990123456789", "1990123456789")  # birth year + 13 digits
    assert not o.nid_equal("1990123456789", "1990123456780")


def test_compare_and_verdict():
    info = {"status": "OK", "nids": ["1990123456789"], "dobs": ["1990-03-14"]}
    assert (
        o.verdict(o.compare(info, "1990123456789", "1990-03-14"))["result"] == "match"
    )
    v = o.verdict(o.compare(info, "1990123456780", "1990-03-14"))
    assert v["result"] == "mismatch" and v["mismatched"] == ["national ID number"]
    assert (
        o.verdict(
            o.compare({"status": "UNREADABLE", "nids": [], "dobs": []}, "1", "2")
        )["result"]
        == "unverified"
    )
    assert o.verdict(o.compare(None, "1", "2"))["result"] == "missing"


# ------------------------------------------------------------------ screening and routing
def test_matching_document_passes(client, auth):
    h = auth("officer")
    d = submit(client, h, make_app(client, h)).json()
    assert (
        checks(d)["document_ocr"]["status"] == "PASSED"
        and d["status"] == "PENDING_REVIEW"
        and d["risk_score"] == 0
    )


def test_dob_mismatch_is_marked_scored_and_sent_to_compliance(client, auth):
    h = auth("officer")
    d = submit(client, h, make_app(client, h, ocr={"dob": "1991-05-05"})).json()
    assert d["status"] == "PENDING_COMPLIANCE" and d["risk_level"] == "high"
    c = checks(d)["document_ocr"]
    assert (
        c["status"] == "FLAGGED"
        and c["factor"] == "doc_mismatch"
        and "date of birth" in c["detail"]
    )
    assert "doc_mismatch" in [f["key"] for f in d["risk_factors"]]
    assert "national ID number" not in c["detail"]


def test_nid_mismatch_and_both_fields(client, auth):
    h = auth("officer")
    d = submit(client, h, make_app(client, h, ocr={"nid": "1990050500999"})).json()
    assert (
        checks(d)["document_ocr"]["factor"] == "doc_mismatch"
        and d["status"] == "PENDING_COMPLIANCE"
    )
    both = submit(
        client,
        h,
        make_app(
            client,
            h,
            national_id="1990050500002",
            ocr={"nid": "1990050500998", "dob": "1980-01-01"},
        ),
    ).json()
    assert (
        "national ID number and date of birth" in checks(both)["document_ocr"]["detail"]
    )


def test_unreadable_document_needs_manual_check(client, auth):
    h = auth("officer")
    d = submit(client, h, make_app(client, h, ocr="")).json()
    c = checks(d)["document_ocr"]
    assert c["status"] == "MANUAL_REVIEW" and c["factor"] == "doc_unverified"
    assert (
        d["status"] == "PENDING_COMPLIANCE"
        and d["risk_level"] == "medium"
        and d["risk_score"] == 30
    )


def test_partly_readable_document_is_unverified(client, auth):
    h = auth("officer")
    only_nid = f"NID No: {GOOD['national_id']}"
    d = submit(client, h, make_app(client, h, ocr=only_nid)).json()
    c = checks(d)["document_ocr"]
    assert (
        c["factor"] == "doc_unverified"
        and "date of birth" in c["detail"]
        and "national ID" not in c["detail"]
    )


def test_no_personal_values_leak_into_stored_screening(client, auth, db):
    h = auth("officer")
    ref = make_app(client, h, ocr={"dob": "1991-05-05", "nid": "1990050500999"})
    submit(client, h, ref)
    stored = json.dumps(
        db.execute(text("select screening, risk_factors from applicants")).all(),
        default=str,
    )
    for secret in (
        GOOD["national_id"],
        "1990050500999",
        "1990-05-05",
        "1991-05-05",
        "05 May 1990",
    ):
        assert secret not in stored


def test_ocr_result_is_encrypted_at_rest(client, auth, db):
    make_app(client, auth("officer"))
    doc = db.scalar(
        select(ApplicationDocument).where(ApplicationDocument.doc_type == "nid_copy")
    )
    assert (
        doc.ocr_status == "OK"
        and doc.ocr_enc
        and GOOD["national_id"] not in doc.ocr_enc
        and "1990-05-05" not in doc.ocr_enc
    )


def test_only_nid_copy_is_ocr_checked(client, auth, db):
    make_app(client, auth("officer"))
    others = db.scalars(
        select(ApplicationDocument).where(ApplicationDocument.doc_type != "nid_copy")
    ).all()
    assert others and all(d.ocr_enc is None for d in others)


# ------------------------------------------------------------------ officer feedback while registering
def test_upload_reports_match_and_document_check_tracks_edits(client, auth):
    h = auth("officer")
    ref = make_app(client, h, docs=False)
    up = client.post(
        f"/api/v1/applications/{ref}/documents",
        headers=h,
        data={"doc_type": "nid_copy"},
        files={
            "file": (
                "nid.png",
                nid_doc(f"Date of Birth: 05 May 1990\nNID No: {GOOD['national_id']}"),
            )
        },
    )
    assert up.status_code == 201 and up.json()["ocr"]["result"] == "match"
    client.put(
        f"/api/v1/applications/{ref}", headers=h, json={"national_id": "1990050500777"}
    )  # officer corrects a field
    chk = client.get(f"/api/v1/applications/{ref}/document-check", headers=h).json()
    assert (
        chk["result"] == "mismatch"
        and chk["nid_match"] is False
        and chk["dob_match"] is True
    )
    assert GOOD["national_id"] not in json.dumps(
        chk
    ) and "1990050500777" not in json.dumps(chk)


def test_edit_after_upload_is_caught_at_submission(client, auth):
    h = auth("officer")
    ref = make_app(client, h)
    client.put(
        f"/api/v1/applications/{ref}", headers=h, json={"date_of_birth": "1985-01-01"}
    )
    d = submit(client, h, ref).json()
    assert checks(d)["document_ocr"]["factor"] == "doc_mismatch"


def test_replacing_the_document_reruns_ocr(client, auth):
    h = auth("officer")
    ref = make_app(client, h, ocr="")
    assert (
        client.get(f"/api/v1/applications/{ref}/document-check", headers=h).json()[
            "result"
        ]
        == "unverified"
    )
    good = nid_doc(f"Date of Birth: 05 May 1990\nNID No: {GOOD['national_id']}")
    client.post(
        f"/api/v1/applications/{ref}/documents",
        headers=h,
        data={"doc_type": "nid_copy"},
        files={"file": ("n.png", good)},
    )
    assert (
        client.get(f"/api/v1/applications/{ref}/document-check", headers=h).json()[
            "result"
        ]
        == "match"
    )


def test_old_documents_without_ocr_are_checked_lazily(client, auth, db):
    h = auth("officer")
    ref = make_app(client, h)
    db.execute(
        text("update application_documents set ocr_enc = null, ocr_status = null")
    )
    db.commit()
    assert (
        client.get(f"/api/v1/applications/{ref}/document-check", headers=h).json()[
            "result"
        ]
        == "match"
    )


def test_document_check_permissions(client, auth, db, users):
    from tests.conftest import make_user, login
    from app.models.user import Role

    ref = make_app(client, auth("officer"))
    make_user(db, "officer2", Role.OFFICER)
    other = {
        "Authorization": f"Bearer {login(client, 'officer2').json()['access_token']}"
    }
    assert (
        client.get(
            f"/api/v1/applications/{ref}/document-check", headers=other
        ).status_code
        == 404
    )
    submit(client, auth("officer"), ref)
    assert (
        client.get(
            f"/api/v1/applications/{ref}/document-check", headers=auth("reviewer")
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/applications/{ref}/document-check", headers=auth("admin")
        ).status_code
        == 403
    )


def test_doc_rules_are_configurable_and_compliance_can_resolve(client, auth):
    h, admin = auth("officer"), auth("admin")
    ref = make_app(client, h, ocr={"dob": "1991-05-05"})
    assert submit(client, h, ref).json()["status"] == "PENDING_COMPLIANCE"
    assert (
        decide(client, auth("reviewer"), ref, "approve", "x" * 20).status_code == 403
    )  # reviewer cannot touch it
    r = decide(
        client,
        auth("compliance"),
        ref,
        "reject",
        "Document shows a different date of birth",
    )
    assert r.json()["status"] == "REJECTED"
    client.put(
        "/api/v1/risk-rules/doc_mismatch", headers=admin, json={"enabled": False}
    )
    d = submit(
        client,
        h,
        make_app(client, h, national_id="1990050500555", ocr={"dob": "1991-05-05"}),
    ).json()
    assert (
        "doc_mismatch" not in [f["key"] for f in d["risk_factors"]]
        and d["status"] == "PENDING_REVIEW"
    )


# ------------------------------------------------------------------ real OCR engine (skipped if not installed)
real = pytest.importorskip("rapidocr_onnxruntime")


def _card(
    lines=(
        "Name: Rahim Uddin (DEMO)",
        "Date of Birth: 14 Mar 1990",
        "NID No: 1990123456789",
    ),
):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (900, 360), "white")
    d, f, y = ImageDraw.Draw(img), ImageFont.load_default(size=30), 30
    for ln in lines:
        d.text((40, y), ln, fill="black", font=f)
        y += 62
    return img


def _bytes(img, fmt):
    b = io.BytesIO()
    img.save(b, fmt, **({"quality": 70} if fmt == "JPEG" else {}))
    return b.getvalue()


TEXT_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
    b"4 0 obj<</Length 85>>stream\nBT /F1 14 Tf 20 120 Td (Date of Birth: 14 Mar 1990) Tj 0 -30 Td (NID No: 1990123456789) Tj ET\n"
    b"endstream endobj\n5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
)


@pytest.fixture
def real_engine(monkeypatch):
    monkeypatch.setattr(o, "extract_text", o.extract_text_real)


@pytest.mark.parametrize("kind", ["png", "jpeg", "scanned_pdf", "text_pdf"])
def test_real_engine_reads_png_jpeg_and_pdf(real_engine, kind):
    img = _card()
    data, ctype = {
        "png": (_bytes(img, "PNG"), "image/png"),
        "jpeg": (_bytes(img, "JPEG"), "image/jpeg"),
        "scanned_pdf": (_bytes(img, "PDF"), "application/pdf"),
        "text_pdf": (TEXT_PDF, "application/pdf"),
    }[kind]
    r = o.extract_identity(data, ctype)
    assert (
        r["status"] == "OK"
        and "1990123456789" in r["nids"]
        and "1990-03-14" in r["dobs"]
    ), r


def test_real_engine_full_flow_match_and_mismatch(real_engine, client, auth):
    h = auth("officer")
    ref = make_app(
        client,
        h,
        docs=False,
        full_name="Rahim Uddin",
        national_id="1990123456789",
        date_of_birth="1990-03-14",
    )
    for t, content in (("photo", PNG), ("address_proof", PNG)):
        client.post(
            f"/api/v1/applications/{ref}/documents",
            headers=h,
            data={"doc_type": t},
            files={"file": ("x.png", content)},
        )
    up = client.post(
        f"/api/v1/applications/{ref}/documents",
        headers=h,
        data={"doc_type": "nid_copy"},
        files={"file": ("nid.png", _bytes(_card(), "PNG"))},
    )
    assert up.json()["ocr"]["result"] == "match"
    client.put(
        f"/api/v1/applications/{ref}", headers=h, json={"date_of_birth": "1992-03-14"}
    )
    d = submit(client, h, ref).json()
    assert checks(d)["document_ocr"]["factor"] == "doc_mismatch"


def test_real_engine_survives_blank_and_oversized_images(real_engine):
    from PIL import Image

    blank = _bytes(Image.new("RGB", (600, 300), "white"), "PNG")
    assert o.extract_identity(blank, "image/png")["status"] == "UNREADABLE"
    huge = _bytes(
        Image.new("L", (6000, 5000)), "PNG"
    )  # 30 MP "decompression bomb", tiny on disk
    assert (
        len(huge) < 5 * 1024 * 1024
        and o.extract_identity(huge, "image/png")["status"] == "ERROR"
    )
    assert (
        o.extract_identity(b"%PDF-1.4 this is not a real pdf", "application/pdf")[
            "status"
        ]
        == "ERROR"
    )
