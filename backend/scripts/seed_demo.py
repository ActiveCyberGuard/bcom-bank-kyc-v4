"""Seed DEMO / NON-PRODUCTION data: 4 role users, a mock watchlist and synthetic applicants.

Usage:  DEMO_PASSWORD='<strong password>' python -m scripts.seed_demo
Everything here is fictional. No real people, IDs, or watchlists.
"""

import io
import os
import random
import secrets
from datetime import date
from datetime import timedelta

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.application import Applicant
from app.models.base import utcnow
from app.models.screening import WatchlistEntry
from app.models.user import Role, User
from app.security.passwords import hash_password, validate_password_strength
from app.services import application_service as svc
from app.services import document_service

DEMO = [
    ("officer1", "Nadia Rahman (Demo)", Role.OFFICER),
    ("reviewer1", "Imran Chowdhury (Demo)", Role.REVIEWER),
    ("compliance1", "Farzana Karim (Demo)", Role.COMPLIANCE),
    ("admin1", "Tahmid Hasan (Demo)", Role.ADMIN),
    ("maintainer1", "Sabbir Ahmed (Demo, DevOps)", Role.MAINTAINER),
]

WATCHLIST = [
    (
        "sanctions",
        "Rashed Mahmud Talukder",
        "1975-03-14",
        "1975123456789",
        "MOCK sanctions entry S-001",
    ),
    (
        "sanctions",
        "Iqbal Kabir Mondol",
        "1980-11-02",
        None,
        "MOCK sanctions entry S-002",
    ),
    (
        "pep",
        "Anwar Hossain Sarker",
        "1968-07-02",
        None,
        "MOCK PEP: former district official",
    ),
    (
        "pep",
        "Shirin Sultana Begum",
        "1972-01-20",
        None,
        "MOCK PEP: family member of official",
    ),
]


def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def make_documents(name: str, dob: str, nid: str, mode) -> dict[str, tuple[str, bytes]]:
    """Synthetic NID copy (text is real, so OCR genuinely reads it), photo and address proof. DEMO only."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=30)
    born = date.fromisoformat(dob)
    if mode == "dob_mismatch":  # the card says a different birth year than the form
        born = born.replace(year=born.year - 1, day=min(born.day, 28))
    if mode == "blank":  # smudged, unreadable scan
        card = Image.new("RGB", (1000, 420), "#e4e4e4")
        ImageDraw.Draw(card).line([(0, 60), (1000, 360)], fill="#bdbdbd", width=40)
    else:
        card = Image.new("RGB", (1000, 420), "white")
        d = ImageDraw.Draw(card)
        rows = [
            "NATIONAL ID CARD (DEMO)",
            f"Name: {name}",
            f"Date of Birth: {born.day:02d} {born.strftime('%b')} {born.year}",
            f"NID No: {nid}",
        ]
        for i, text in enumerate(rows):
            d.text((40, 40 + i * 80), text, fill="black", font=font)
    photo = Image.new("RGB", (300, 360), "#cfd8e3")
    pd = ImageDraw.Draw(photo)
    pd.ellipse((90, 50, 210, 170), fill="#8aa0b8")
    pd.ellipse((40, 190, 260, 420), fill="#8aa0b8")
    bill = Image.new("RGB", (900, 400), "white")
    ImageDraw.Draw(bill).text(
        (40, 40), f"UTILITY BILL (DEMO)  -  {name}", fill="black", font=font
    )
    pdf = io.BytesIO()
    bill.save(pdf, "PDF")
    return {
        "nid_copy": ("nid.png", _png(card)),
        "photo": ("photo.png", _png(photo)),
        "address_proof": ("bill.pdf", pdf.getvalue()),
    }


BASE = dict(
    gender="male",
    nationality="Bangladeshi",
    district="Dhaka",
    postal_code="1207",
    account_type="savings",
    occupation="Software Engineer",
    source_of_funds="salary",
    monthly_income=85000,
    employer="Demo Tech Ltd",
    nominee_relationship="Spouse",
    phone="01711000000",
    present_address="House 12, Road 5, Dhanmondi",
    permanent_address="Village Demo, Upazila Demo",
    nominee_contact="01811000000",
    email=None,
)

# (name, dob, nid, overrides, docs: True | False | 'dob_mismatch' | 'blank', final action)
APPLICANTS = [
    (
        "Ayesha Siddiqua",
        "1992-04-11",
        "1992041100001",
        dict(gender="female", account_type="salary"),
        True,
        "approve",
    ),
    (
        "Mahfuzur Rahman",
        "1988-09-23",
        "1988092300002",
        dict(
            account_type="current",
            occupation="Trader",
            source_of_funds="business",
            monthly_income=180000,
        ),
        True,
        "approve",
    ),
    (
        "Sumaiya Akter",
        "1995-01-30",
        "1995013000003",
        dict(
            gender="female",
            account_type="student",
            occupation="Graduate Student",
            monthly_income=25000,
            source_of_funds="savings",
        ),
        True,
        None,
    ),
    (
        "Kamrul Hasan",
        "1990-06-15",
        "1990061500004",
        dict(district="Chattogram", postal_code="4000"),
        True,
        None,
    ),
    (
        "Tanvir Ahmed",
        "1993-12-05",
        "1993120500005",
        dict(source_of_funds="other_unverified", occupation="Freelancer"),
        True,
        None,
    ),
    (
        "Nusrat Jahan",
        "1991-08-19",
        "1991081900006",
        dict(gender="female", source_of_funds="other_unverified", monthly_income=60000),
        True,
        "reject",
    ),
    (
        "Rashed Mahmud Talukder",
        "1975-03-14",
        "1975123456789",
        dict(
            account_type="current",
            occupation="Businessman",
            source_of_funds="business",
            monthly_income=500000,
        ),
        True,
        None,
    ),
    (
        "Dr. Anwar Hossain Sarker",
        "1968-07-02",
        "1968070200008",
        dict(
            occupation="Consultant",
            source_of_funds="pension",
            monthly_income=120000,
            district="Rajshahi",
            postal_code="6000",
        ),
        True,
        "approve",
    ),
    (
        "Mahbub Alam Chowdhury",
        "1987-02-27",
        "1988092300002",
        dict(
            source_of_funds="other_unverified",
            occupation="Trader",
            monthly_income=90000,
        ),
        True,
        None,
    ),
    (
        "Farhan Sadik",
        "2001-10-10",
        "20011010",
        dict(
            occupation="Student",
            monthly_income=400000,
            source_of_funds="remittance",
            account_type="student",
        ),
        True,
        "reject",
    ),
    (
        "Rafiq Islam",
        "2012-05-05",
        "2012050500011",
        dict(
            account_type="student",
            occupation="School Student",
            monthly_income=0,
            source_of_funds="savings",
        ),
        True,
        "reject",
    ),
    (
        "Shirin Sultana",
        "1972-01-20",
        "1972012000012",
        dict(gender="female", occupation="Teacher", monthly_income=55000),
        True,
        "approve",
    ),
    (
        "Jahid Hasan",
        "1994-03-03",
        "1994030300013",
        dict(district="Sylhet", postal_code="3100"),
        False,
        None,
    ),
    (
        "Taslima Khatun",
        "1996-07-07",
        "1996070700014",
        dict(gender="female", occupation="Nurse", monthly_income=48000),
        True,
        "draft",
    ),
    (  # NID copy shows a different birth year than typed -> OCR mismatch -> Compliance
        "Imtiaz Karim",
        "1989-07-21",
        "1989072100015",
        dict(occupation="Accountant", monthly_income=72000),
        "dob_mismatch",
        None,
    ),
    (  # smudged scan nobody can read -> OCR unverified -> Compliance
        "Lutfa Begum",
        "1993-10-09",
        "1993100900016",
        dict(
            gender="female",
            occupation="Shopkeeper",
            source_of_funds="business",
            monthly_income=60000,
        ),
        "blank",
        None,
    ),
]


def seed_users(db, password: str) -> dict:
    users = {}
    for username, name, role in DEMO:
        u = db.scalar(select(User).where(User.username == username))
        if not u:
            u = User(
                username=username,
                email=f"{username}@demo.example.com",
                full_name=name,
                role=role.value,
                password_hash=hash_password(password),
            )
            db.add(u)
        users[role.value] = u
    for lt, name, dob, nid, note in WATCHLIST:
        if not db.scalar(select(WatchlistEntry).where(WatchlistEntry.name == name)):
            db.add(
                WatchlistEntry(
                    list_type=lt,
                    name=name,
                    date_of_birth=dob,
                    national_id=nid,
                    note=note,
                )
            )
    db.commit()
    return users


def seed_applicants(db, users: dict) -> int:
    if db.scalar(select(Applicant.id).limit(1)):
        return 0
    rng = random.Random(42)  # nosec B311 - deterministic demo timestamps only
    officer, reviewer, compliance = (
        users["officer"],
        users["reviewer"],
        users["compliance"],
    )
    for i, (name, dob, nid, extra, docs, final) in enumerate(APPLICANTS):
        slug = name.lower().replace(" ", ".").replace("..", ".")
        data = {
            **BASE,
            "full_name": name,
            "date_of_birth": dob,
            "national_id": nid,
            "email": f"{slug}@demo.example.com",
            "nominee_name": f"Nominee of {name.split()[0]}",
            **extra,
        }
        app = svc.create_draft(
            db, officer, {k: v for k, v in data.items() if v is not None}
        )
        if i == 8:
            app.status = app.status  # duplicate NID of applicant #2 is intentional
        db.flush()
        if docs:
            for t, (fname, content) in make_documents(name, dob, nid, docs).items():
                document_service.save_document(db, app, t, fname, content)
        db.commit()
        if final != "draft":
            svc.submit(db, officer, app)
            if app.status == "PENDING_REVIEW" and final in ("approve", "reject"):
                svc.decide(
                    db,
                    reviewer,
                    app,
                    final,
                    "Documents verified"
                    if final == "approve"
                    else "Source of funds could not be verified",
                )
            elif app.status == "PENDING_COMPLIANCE" and final in ("approve", "reject"):
                svc.decide(
                    db,
                    compliance,
                    app,
                    final,
                    "Reviewed by compliance: PEP relationship is not material"
                    if final == "approve"
                    else "Ineligible or inconsistent profile under AML policy",
                )
        # spread timestamps over the past ~7 weeks so the trend charts have shape
        offset = timedelta(days=rng.randint(0, 48), hours=rng.randint(0, 20))
        app.created_at = utcnow() - offset
        if app.submitted_at:
            app.submitted_at = app.created_at + timedelta(hours=1)
        if app.decided_at:
            app.decided_at = app.submitted_at + timedelta(hours=rng.randint(3, 40))
        db.commit()
    return len(APPLICANTS)


def seed_money(db, users: dict) -> int:
    """Fund the demo accounts and run a few transactions, including one the sanctions/PEP rule blocks."""
    from sqlalchemy import select

    from app.models.application import Account, Applicant
    from app.models.transaction import Transaction
    from app.services import transaction_service as txs

    if db.scalar(select(Transaction.id).limit(1)):
        return 0
    officer = users["officer"]
    numbers: dict[str, str] = {}
    for acct in db.scalars(select(Account)):
        holder = svc.get_pii(db.get(Applicant, acct.applicant_id)).get("full_name", "")
        numbers[holder.split(",")[0]] = acct.account_number
    funds = {
        "Ayesha Siddiqua": 12_000_000,
        "Mahfuzur Rahman": 9_000_000,
        "Shirin Sultana": 7_500_000,
        "Dr. Anwar Hossain Sarker": 20_000_000,
    }
    for name, amount in funds.items():
        if name in numbers:
            db.scalar(
                select(Account).where(Account.account_number == numbers[name])
            ).balance = amount
    db.commit()

    def attempt(kind, src, dst, amount, note):
        try:
            txs.execute(
                db,
                officer,
                tx_type=kind,
                from_number=numbers[src],
                to_number=numbers.get(dst) if dst else None,
                amount=amount,
                note=note,
                ip="127.0.0.1",
            )
        except txs.TxError:
            pass  # a block is the expected, recorded outcome

    attempt("transfer", "Ayesha Siddiqua", "Mahfuzur Rahman", 250_000, "Rent")
    attempt("withdrawal", "Mahfuzur Rahman", None, 80_000, "Cash")
    attempt(
        "transfer",
        "Ayesha Siddiqua",
        "Mahfuzur Rahman",
        5_500_000,
        "Property payment, over 50 lakh and screened clean",
    )
    attempt(
        "transfer",
        "Dr. Anwar Hossain Sarker",
        "Mahfuzur Rahman",
        6_000_000,
        "Blocked: confirmed PEP, over 50 lakh",
    )
    attempt(
        "withdrawal",
        "Shirin Sultana",
        None,
        5_000_000,
        "Blocked: potential PEP match, exactly 50 lakh",
    )
    return 5


def main() -> None:
    password = os.environ.get("DEMO_PASSWORD")
    generated = password is None
    if generated:
        password = secrets.token_urlsafe(12) + "aA1!"
    validate_password_strength(password)
    with SessionLocal() as db:
        users = seed_users(db, password)
        n = seed_applicants(db, users)
        seed_money(db, users)
    print("Demo users: " + ", ".join(u for u, _, _ in DEMO))
    print(
        f"Seeded {n} synthetic applicants"
        if n
        else "Applicants already present, skipped"
    )
    if generated:
        print(f"Generated password (shown once): {password}")


if __name__ == "__main__":
    main()
