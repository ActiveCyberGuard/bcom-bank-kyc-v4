from datetime import date

from app.models.screening import WatchlistEntry

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82"
)
PDF = b"%PDF-1.4\n%demo\n"

GOOD = dict(
    full_name="Test Applicant One",
    date_of_birth="1990-05-05",
    gender="male",
    nationality="Bangladeshi",
    national_id="1990050500001",
    email="t1@demo.example.com",
    phone="01711223344",
    present_address="House 1, Road 2, Gulshan",
    permanent_address="Village X, Upazila Y",
    district="Dhaka",
    postal_code="1212",
    account_type="savings",
    occupation="Engineer",
    source_of_funds="salary",
    monthly_income=70000,
    employer="Demo Ltd",
    nominee_name="Nominee One",
    nominee_relationship="Spouse",
    nominee_contact="01811223344",
)


def watchlist(db):
    db.add_all(
        [
            WatchlistEntry(
                list_type="sanctions",
                name="Bad Actor Example",
                date_of_birth="1970-01-01",
                national_id="1970010100099",
                note="MOCK S",
            ),
            WatchlistEntry(
                list_type="pep",
                name="Pep Person Example",
                date_of_birth="1965-02-02",
                note="MOCK P",
            ),
        ]
    )
    db.commit()


def doc_text(nid, dob_iso):
    d = date.fromisoformat(dob_iso)
    return f"Name: Demo Person\nDate of Birth: {d.day:02d} {d.strftime('%b')} {d.year}\nNID No: {nid}"


def nid_doc(text):
    """A valid PNG whose OCR text (for the fake engine) is `text`."""
    return PNG + b"\nOCRTEXT:" + text.encode()


def make_app(client, h, docs=True, ocr=None, **over):
    """ocr=None: NID copy matches typed values; ocr='' unreadable; ocr='text' literal; ocr={'nid':..,'dob':..} overrides."""
    typed = {**GOOD, **over}
    r = client.post("/api/v1/applications", headers=h, json=typed)
    assert r.status_code == 201, r.text
    ref = r.json()["ref"]
    if docs:
        if ocr is None:
            text = doc_text(typed["national_id"], typed["date_of_birth"])
        elif isinstance(ocr, dict):
            text = doc_text(
                ocr.get("nid", typed["national_id"]),
                ocr.get("dob", typed["date_of_birth"]),
            )
        else:
            text = ocr
        files = {
            "nid_copy": (nid_doc(text), "n.png"),
            "photo": (PNG, "p.png"),
            "address_proof": (PDF, "a.pdf"),
        }
        for t, (content, name) in files.items():
            u = client.post(
                f"/api/v1/applications/{ref}/documents",
                headers=h,
                data={"doc_type": t},
                files={"file": (name, content)},
            )
            assert u.status_code == 201, u.text
    return ref


def submit(client, h, ref):
    return client.post(f"/api/v1/applications/{ref}/submit", headers=h)


def decide(client, h, ref, action, reason=None):
    return client.post(
        f"/api/v1/applications/{ref}/decision",
        headers=h,
        json={"action": action, "reason": reason},
    )
