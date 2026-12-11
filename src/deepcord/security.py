from __future__ import annotations

import hashlib
import secrets

PBKDF2_ITERATIONS = 200_000
_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> tuple[bool, bool]:
    """Verify password against PBKDF2 or legacy SHA-256 hash.

    Returns ``(ok, needs_rehash)``.
    """
    if not isinstance(stored_hash, str) or not stored_hash:
        return (False, False)

    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$")
        if len(parts) != 4:
            return (False, False)
        _, iter_s, salt, expected = parts
        try:
            iterations = int(iter_s)
        except ValueError:
            return (False, False)
        if iterations <= 0 or not salt or not expected:
            return (False, False)
        computed = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        ok = secrets.compare_digest(computed, expected)
        return (ok, False)

    if len(stored_hash) == 64 and all(c in _HEX_CHARS for c in stored_hash):
        computed = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if secrets.compare_digest(computed, stored_hash.lower()):
            return (True, True)
        return (False, False)

    return (False, False)


def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_hex(nbytes)
