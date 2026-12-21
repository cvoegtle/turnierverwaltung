"""Password hashing, validation, and verification helpers (stdlib only)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Optional

MIN_PASSWORD_LENGTH = 4
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_MAXMEM = 32 * 1024 * 1024


def validate_password(password: str, confirm_password: Optional[str] = None) -> None:
    """Validates a password and optional confirmation string."""
    if not isinstance(password, str) or not password or not password.strip():
        raise ValueError("Passwort darf nicht leer sein.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Das Passwort muss mindestens {MIN_PASSWORD_LENGTH} Zeichen lang sein.")
    if confirm_password is not None and password != confirm_password:
        raise ValueError("Die eingegebenen Passwörter stimmen nicht überein.")


def hash_password(password: str) -> str:
    """Hashes a validated password using scrypt with a random 16-byte salt."""
    validate_password(password)
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=SCRYPT_MAXMEM,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt:{SCRYPT_N}:{SCRYPT_R}:{SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password_hash: Optional[str], candidate: str) -> bool:
    """Verifies a candidate password against a stored scrypt hash in constant time."""
    if (
        not password_hash
        or not candidate
        or not isinstance(password_hash, str)
        or not isinstance(candidate, str)
    ):
        return False

    try:
        parts = password_hash.split("$")
        if len(parts) != 3:
            return False

        algo_parts = parts[0].split(":")
        if len(algo_parts) != 4 or algo_parts[0] != "scrypt":
            return False

        n = int(algo_parts[1])
        r = int(algo_parts[2])
        p = int(algo_parts[3])

        if n < 2 or (n & (n - 1)) != 0 or n > 2**20 or not (1 <= r <= 64) or not (1 <= p <= 16):
            return False

        salt = bytes.fromhex(parts[1])
        expected_dk = bytes.fromhex(parts[2])
        if not expected_dk:
            return False

        maxmem = max(SCRYPT_MAXMEM, 256 * n * r)
        computed_dk = hashlib.scrypt(
            candidate.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            maxmem=maxmem,
            dklen=len(expected_dk),
        )
        return hmac.compare_digest(computed_dk, expected_dk)
    except ValueError:
        return False


def password_fingerprint(password_hash: Optional[str]) -> str:
    """Returns a short SHA-256 fingerprint of a stored password hash."""
    if not password_hash:
        return ""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


if __name__ == "__main__":
    import getpass
    import sys

    pw = getpass.getpass("Admin-Passwort eingeben: ")
    pw_confirm = getpass.getpass("Admin-Passwort bestätigen: ")
    try:
        validate_password(pw, pw_confirm)
    except ValueError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        sys.exit(1)

    pw_hash = hash_password(pw)
    print("\nGenerierter Hash (ADMIN_PASSWORD_HASH):")
    print(pw_hash)
    print("\nCloud Run setzen (einfache Anführungszeichen beibehalten!):")
    print(
        "gcloud run services update turnierverwaltung "
        "--project spieleclub-turnier-verwaltung "
        "--region europe-west1 "
        f"--update-env-vars 'ADMIN_PASSWORD_HASH={pw_hash}'"
    )

