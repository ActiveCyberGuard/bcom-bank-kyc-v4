"""Read the national ID number and date of birth from an uploaded NID copy (PNG, JPG or PDF).

Everything runs locally (RapidOCR/ONNX + pdfium): no document ever leaves the server.
Extracted values are PII, so callers store them only encrypted. Nothing here logs them.
"""

import io
import re
import threading
from datetime import date

MAX_PIXELS = 25_000_000  # refuse "decompression bomb" images
MAX_SIDE = 2400  # downscale before OCR (speed + memory)
MAX_PDF_PAGES = 2
VALID_NID_LENGTHS = (10, 13, 17)
MIN_EMBEDDED_TEXT = 20  # PDF with at least this much real text needs no OCR

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_MONTH = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_MONTH_NUM = {
    m: i
    for i, m in enumerate(
        [
            "jan",
            "feb",
            "mar",
            "apr",
            "may",
            "jun",
            "jul",
            "aug",
            "sep",
            "oct",
            "nov",
            "dec",
        ],
        1,
    )
}
_DATE_TEXT = re.compile(rf"(\d{{1,2}})\s*[-/.,]?\s*{_MONTH}\s*[-/.,]?\s*(\d{{4}})")
_DATE_DMY = re.compile(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})")
_DATE_ISO = re.compile(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})")
_DIGIT_RUN = re.compile(r"[0-9OoIlSB|][0-9OoIlSB| \-]{8,24}[0-9OoIlSB|]")
_LOOKALIKE = str.maketrans(
    {"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", "S": "5", "B": "8"}
)

_engine = None
_engine_lock = threading.Lock()
_pdf_lock = threading.Lock()  # pdfium is not thread-safe
_slots = threading.Semaphore(2)  # bound concurrent OCR (CPU heavy)


class OcrError(Exception):
    pass


# ----------------------------------------------------------------------------- reading
def _get_engine():
    global _engine
    with _engine_lock:
        if _engine is None:
            from rapidocr_onnxruntime import (
                RapidOCR,
            )  # imported lazily: the app still starts without it

            _engine = RapidOCR()
        return _engine


def _open_image(data: bytes):
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    img = Image.open(io.BytesIO(data))
    if img.width * img.height > MAX_PIXELS:
        raise OcrError("image too large")
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.split()[-1])
        img = flat
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return img


def _pdf_text_or_images(data: bytes):
    import pypdfium2 as pdfium

    with _pdf_lock:
        pdf = pdfium.PdfDocument(data)
        pages = min(len(pdf), MAX_PDF_PAGES)
        text = "\n".join(pdf[i].get_textpage().get_text_range() for i in range(pages))
        if len(re.sub(r"\s", "", text)) >= MIN_EMBEDDED_TEXT:
            return text, []
        images = []
        for i in range(pages):
            w, h = pdf[i].get_size()
            images.append(
                pdf[i].render(scale=min(3.0, MAX_SIDE / max(w, h, 1))).to_pil()
            )
        return "", images


def extract_text_real(data: bytes, content_type: str) -> str:
    """Return all text found in the document (lines separated by newlines)."""
    import numpy as np

    if content_type == "application/pdf":
        text, images = _pdf_text_or_images(data)
        if text:
            return text
    else:
        images = [_open_image(data)]
    engine = _get_engine()
    lines: list[str] = []
    with _slots:
        for img in images:
            result, _ = engine(np.asarray(img))
            lines.extend(item[1] for item in (result or []))
    return "\n".join(lines)


def extract_text(data: bytes, content_type: str) -> str:
    return extract_text_real(
        data, content_type
    )  # indirection so tests can substitute a fake


# ----------------------------------------------------------------------------- parsing
def find_nids(text: str) -> list[str]:
    """Digit groups of 10, 13 or 17 digits (spaces/hyphens allowed inside, O/I/S/B look-alikes repaired)."""
    found: list[str] = []
    for line in text.translate(_BN_DIGITS).splitlines():
        for m in _DIGIT_RUN.finditer(line):
            run = m.group(0)
            if sum(c.isdigit() for c in run) < 6:
                continue
            digits = re.sub(r"[ \-]", "", run.translate(_LOOKALIKE))
            if (
                digits.isdigit()
                and len(digits) in VALID_NID_LENGTHS
                and digits not in found
            ):
                found.append(digits)
    return found


def _dates_in(line: str) -> list[str]:
    line = line.translate(_BN_DIGITS).lower()
    out: list[str] = []

    def add(y: int, m: int, d: int) -> None:
        try:
            if 1900 <= y <= date.today().year:
                iso = date(y, m, d).isoformat()
                if iso not in out:
                    out.append(iso)
        except ValueError:
            pass

    for d, mon, y in _DATE_TEXT.findall(line):
        add(int(y), _MONTH_NUM[mon[:3]], int(d))
    for d, m, y in _DATE_DMY.findall(line):  # Bangladesh convention: day first
        add(int(y), int(m), int(d))
    for y, m, d in _DATE_ISO.findall(line):
        add(int(y), int(m), int(d))
    return out


def find_dobs(text: str) -> list[str]:
    """Dates on the document. If a 'Date of Birth' label exists, only dates beside it count."""
    lines = text.splitlines()
    labelled: list[str] = []
    for i, line in enumerate(lines):
        if re.search(r"birth|dob", line, re.I):
            found = _dates_in(line)
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            # The value may sit on the next line (label/value split by OCR), but never borrow another field's date.
            if not found and not re.search(r"issue|expir|valid|print", nxt, re.I):
                found = _dates_in(nxt)
            for d in found:
                if d not in labelled:
                    labelled.append(d)
    if labelled:
        return labelled
    everything: list[str] = []
    for line in lines:
        for d in _dates_in(line):
            if d not in everything:
                everything.append(d)
    return everything


def extract_identity(data: bytes, content_type: str) -> dict:
    """{'status': OK|UNREADABLE|ERROR, 'nids': [...], 'dobs': [ISO dates]}  (contains PII: store encrypted)."""
    try:
        text = extract_text(data, content_type)
    except (
        Exception
    ):  # unreadable/corrupt/oversized file, or OCR engine not installed: fail safe
        return {"status": "ERROR", "nids": [], "dobs": []}
    nids, dobs = find_nids(text), find_dobs(text)
    return {
        "status": "OK" if (nids or dobs) else "UNREADABLE",
        "nids": nids,
        "dobs": dobs,
    }


# ----------------------------------------------------------------------------- comparing
def nid_equal(a: str, b: str) -> bool:
    if a == b:
        return True
    long_, short = (a, b) if len(a) > len(b) else (b, a)
    return (
        len(long_) == 17 and len(short) == 13 and long_[4:] == short
    )  # 17-digit = birth year + 13-digit


def compare(info: dict | None, typed_nid: str | None, typed_dob: str | None) -> dict:
    """Compare document values with typed values. Returns flags only, never the values themselves."""
    if not info:
        return {
            "ocr_status": "MISSING",
            "nid_found": False,
            "dob_found": False,
            "nid_match": None,
            "dob_match": None,
        }
    nids, dobs = info.get("nids", []), info.get("dobs", [])
    return {
        "ocr_status": info.get("status", "ERROR"),
        "nid_found": bool(nids),
        "dob_found": bool(dobs),
        "nid_match": any(nid_equal(typed_nid, n) for n in nids)
        if (nids and typed_nid)
        else None,
        "dob_match": (typed_dob in dobs) if (dobs and typed_dob) else None,
    }


def verdict(c: dict) -> dict:
    """match | mismatch | unverified | missing, plus which fields."""
    if c["ocr_status"] == "MISSING":
        return {"result": "missing", "mismatched": [], "unread": []}
    mismatched = [
        n
        for n, key in (
            ("national ID number", "nid_match"),
            ("date of birth", "dob_match"),
        )
        if c[key] is False
    ]
    unread = [
        n
        for n, key in (
            ("national ID number", "nid_match"),
            ("date of birth", "dob_match"),
        )
        if c[key] is None
    ]
    result = "mismatch" if mismatched else "unverified" if unread else "match"
    return {"result": result, "mismatched": mismatched, "unread": unread}
