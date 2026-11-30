"""Password generation and Argon2id hashing.

Hashes are PHC strings ($argon2id$v=19$...), verified by the web app with
@node-rs/argon2. Parameters follow the OWASP Password Storage Cheat Sheet
(Argon2id, m=19 MiB, t=2, p=1).
"""

import secrets
import string

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# No ambiguous characters (0/O, 1/l/I) so the printed password is easy to type.
_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
GENERATED_PASSWORD_LENGTH = 24

_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def generate_password(length: int = GENERATED_PASSWORD_LENGTH) -> str:
    if length < 16:
        raise ValueError("generated passwords must be at least 16 characters")
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False
