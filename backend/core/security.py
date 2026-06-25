"""Security primitives: password & PIN hashing, JWT signing/verify, AES envelope encryption.

All crypto uses standard libraries (passlib[argon2], pyjwt, cryptography). No homegrown crypto.
"""
import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Tuple

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import serialization
from passlib.context import CryptContext

from config.settings import get_settings

_settings = get_settings()


# ---------- Password hashing (Argon2id) ----------
_password_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
    argon2__type="id",
    argon2__memory_cost=47104,
    argon2__time_cost=3,
    argon2__parallelism=2,
)


def hash_password(plain: str) -> str:
    """Hash a password using Argon2id."""
    return _password_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time verify a password against an Argon2 hash."""
    try:
        return _password_context.verify(plain, hashed)
    except Exception:
        return False


# ---------- PIN hashing ----------
_pin_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
    argon2__type="id",
    argon2__memory_cost=19456,
    argon2__time_cost=2,
    argon2__parallelism=1,
)


def hash_pin(pin: str) -> str:
    """Hash a numeric PIN (6 digits)."""
    if len(pin) != 6 or not pin.isdigit():
        raise ValueError("PIN must be exactly 6 digits")
    return _pin_context.hash(pin)


def verify_pin(pin: str, hashed: str) -> bool:
    """Constant-time PIN verification."""
    if len(pin) != 6 or not pin.isdigit():
        return False
    try:
        ok = _pin_context.verify(pin, hashed)
    except Exception:
        return False
    # Extra constant-time gate
    return hmac.compare_digest(b"1" if ok else b"0", b"1")


# ---------- AES-256-GCM envelope encryption ----------
def _master_key_bytes() -> bytes:
    """Derive a 32-byte AES key from MASTER_KMS_KEY using SHA-256."""
    return hashlib.sha256(_settings.MASTER_KMS_KEY.encode("utf-8")).digest()


def encrypt_secret(plaintext: bytes, associated_data: bytes = b"") -> bytes:
    """Envelope-encrypt a secret using AES-256-GCM. Returns nonce(12) || ciphertext+tag."""
    aesgcm = AESGCM(_master_key_bytes())
    nonce = os.urandom(12)
    ct = aesgcm.encrypt(nonce, plaintext, associated_data)
    return nonce + ct


def decrypt_secret(blob: bytes, associated_data: bytes = b"") -> bytes:
    """Decrypt AES-256-GCM blob produced by encrypt_secret."""
    if len(blob) < 13:
        raise ValueError("Ciphertext too short")
    nonce, ct = blob[:12], blob[12:]
    aesgcm = AESGCM(_master_key_bytes())
    return aesgcm.decrypt(nonce, ct, associated_data)


# ---------- RSA key pair generation for JWT signing ----------
def generate_rsa_keypair(bits: int = 2048) -> Tuple[str, bytes]:
    """Generate an RSA keypair. Returns (public_pem_str, private_pem_bytes)."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return public_pem, private_pem


# ---------- JWT signing & verification ----------
def sign_jwt(
    private_key_pem: bytes,
    kid: str,
    subject: str,
    ttl_seconds: int,
    extra_claims: Dict[str, Any],
    token_type: str = "access",
) -> str:
    """Sign a JWT with RS256 and given kid header."""
    now = datetime.now(timezone.utc)
    payload = {
        "iss": _settings.JWT_ISSUER,
        "aud": _settings.JWT_AUDIENCE,
        "sub": subject,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
        "jti": secrets.token_urlsafe(16),
        "type": token_type,
        **extra_claims,
    }
    return jwt.encode(payload, private_key_pem, algorithm="RS256", headers={"kid": kid})


def decode_jwt_unverified_header(token: str) -> Dict[str, Any]:
    """Return JWT header without verifying — used to look up kid."""
    return jwt.get_unverified_header(token)


def verify_jwt(token: str, public_key_pem: str) -> Dict[str, Any]:
    """Verify a JWT and return its claims. Raises jwt.PyJWTError on failure."""
    return jwt.decode(
        token,
        public_key_pem,
        algorithms=["RS256"],
        audience=_settings.JWT_AUDIENCE,
        issuer=_settings.JWT_ISSUER,
        options={"require": ["exp", "sub", "iat"]},
    )


def random_token_urlsafe(length: int = 48) -> str:
    """Generate a cryptographically-strong opaque token (used for refresh tokens)."""
    return secrets.token_urlsafe(length)


def hash_token(token: str) -> str:
    """SHA-256 hash of an opaque token (refresh token) for at-rest storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def b64encode(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def b64decode(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))
