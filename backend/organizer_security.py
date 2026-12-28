import hashlib
import hmac
import os
import secrets

ORGANIZER_COOKIE = "organizer_session"
PASSWORD_MINIMUM = 15
PASSWORD_MAXIMUM = 128


def only_organizer_username() -> str | None:
    return os.getenv("ORGANIZER_ONLY_USERNAME", "").strip().lower() or None


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + derive_password(password, salt).hex()


def derive_password(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=192 * 1024 * 1024)


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    return hmac.compare_digest(derive_password(password, bytes.fromhex(salt)), bytes.fromhex(digest))


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
