import hashlib
import hmac
import secrets
import threading

_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}
_FREE_CHECKS = threading.BoundedSemaphore(4)  # each check needs 32 MB


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()}"


# Checked when the user is unknown, so the answer takes as long as for a known user.
_NOBODY = hash_password(secrets.token_hex())


def verify_password(password: str, stored: str | None) -> bool:
    salt, expected = (stored or _NOBODY).split(":")
    with _FREE_CHECKS:
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT)
    return hmac.compare_digest(actual, bytes.fromhex(expected)) and stored is not None


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(text: str) -> bytes:
    return hashlib.sha256(text.encode()).digest()
