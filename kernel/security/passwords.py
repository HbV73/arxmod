from __future__ import annotations

import base64
import hashlib
import hmac
import os

from kernel.config import get_settings

_ALGO = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    settings = get_settings()
    iterations = max(int(settings.password_hash_iterations or 390000), 120000)
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{_ALGO}${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algo, iter_s, salt_b64, digest_b64 = encoded_hash.split("$", 3)
        if algo != _ALGO:
            return False
        iterations = int(iter_s)
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(digest_b64.encode())
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)
