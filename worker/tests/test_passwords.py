import pytest

from app.auth.passwords import (
    _ALPHABET,
    GENERATED_PASSWORD_LENGTH,
    generate_password,
    hash_password,
    verify_password,
)


def test_generated_password_is_24_unambiguous_chars() -> None:
    pw = generate_password()
    assert len(pw) == GENERATED_PASSWORD_LENGTH == 24
    assert set(pw) <= set(_ALPHABET)
    assert not set(pw) & set("0O1lI")


def test_generated_passwords_are_unique() -> None:
    assert len({generate_password() for _ in range(200)}) == 200


def test_rejects_short_generated_passwords() -> None:
    with pytest.raises(ValueError):
        generate_password(8)


def test_hash_is_argon2id_phc_string_and_verifies() -> None:
    h = hash_password("correct horse battery staple")
    assert h.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert verify_password(h, "correct horse battery staple")
    assert not verify_password(h, "wrong password")


def test_verify_handles_garbage_hash() -> None:
    assert not verify_password("not-a-hash", "anything")
