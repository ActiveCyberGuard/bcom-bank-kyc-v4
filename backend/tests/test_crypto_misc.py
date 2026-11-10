import pytest

from app.security import crypto
from app.services.screening_service import name_score, normalize_name
from app.utils import masking


def test_crypto_roundtrip_and_tamper_detection():
    token = crypto.encrypt_json({"a": "secret"}, aad=b"x")
    assert crypto.decrypt_json(token, aad=b"x") == {"a": "secret"}
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt_json(token, aad=b"other-record")  # bound to its record
    blob = bytearray(crypto.encrypt_bytes(b"hello"))
    blob[-1] ^= 1
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt_bytes(bytes(blob))
    assert crypto.encrypt_bytes(b"hello") != crypto.encrypt_bytes(
        b"hello"
    )  # random nonce


def test_blind_index_deterministic_and_purpose_bound():
    assert crypto.blind_index("123", "nid") == crypto.blind_index(" 123 ", "nid")
    assert crypto.blind_index("123", "nid") != crypto.blind_index("123", "other")


def test_masking_helpers():
    assert masking.mask_nid("1234567890") == "******7890"
    assert masking.mask_phone("01711223344") == "0171****344"
    assert masking.mask_email("abc@x.com") == "a***@x.com"
    assert masking.mask_dob("1990-05-05") == "1990-**-**"
    assert masking.mask_address("House 1, Road") == "House ***"
    assert masking.mask_nid(None) is None and masking.mask_email("noat") == "noat"


def test_name_matching_ignores_titles_and_order():
    assert normalize_name("Dr. Anwar Hossain") == normalize_name("Hossain Anwar")
    assert name_score("Md. Karim Uddin", "Karim Uddin") == 1.0
    assert name_score("Alice Smith", "Bob Jones") < 0.5
