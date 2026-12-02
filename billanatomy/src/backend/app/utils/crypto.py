"""Cryptographic helpers for encrypting OAuth tokens and signing CSRF state."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.config import Settings

logger = logging.getLogger(__name__)

_KEY_DERIVATION_SALT = b"billanatomy-v1-key-derivation"
_FERNET_KEY_INFO = b"billanatomy-fernet-token-key-v1"
_STATE_SIGNING_INFO = b"billanatomy-oauth-state-v1"
_WARNED_DEV_FALLBACKS: set[str] = set()


class EncryptionConfigurationError(RuntimeError):
    """Raised when required encryption or signing secrets are missing or invalid."""


class TokenDecryptionError(ValueError):
    """Raised when a stored encrypted token cannot be decrypted."""


class StateVerificationError(ValueError):
    """Raised when an OAuth CSRF state parameter fails signature or expiry checks."""


@dataclass(frozen=True, slots=True)
class SignedStatePayload:
    """Verified payload unpacked from an HMAC-signed OAuth state token."""

    provider: str
    nonce: str
    issued_at: int
    expires_at: int


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(f"{encoded}{padding}".encode("ascii"))


def _hkdf_derive(seed: bytes, *, info: bytes, length: int = 32) -> bytes:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=_KEY_DERIVATION_SALT,
        info=info,
    )
    return hkdf.derive(seed)


def _warn_once(tag: str, message: str) -> None:
    if tag not in _WARNED_DEV_FALLBACKS:
        _WARNED_DEV_FALLBACKS.add(tag)
        logger.warning(message)


def _development_seed_material(settings: Settings) -> bytes | None:
    jwt_secret = settings.jwt_secret.get_secret_value().strip()
    if jwt_secret:
        return f"jwt:{jwt_secret}".encode("utf-8")

    client_secret = settings.google_client_secret.get_secret_value().strip()
    if client_secret:
        client_id = settings.google_client_id.strip()
        return f"oauth:{client_secret}:{client_id}:{settings.mongodb_db_name}".encode("utf-8")

    return None


def resolve_fernet_key(settings: Settings) -> bytes:
    """Resolve the active 32-byte URL-safe base64 Fernet encryption key."""
    configured = settings.token_encryption_key.get_secret_value().strip()
    if configured:
        raw_key = configured.encode("utf-8")
        try:
            Fernet(raw_key)
        except (TypeError, ValueError) as exc:
            raise EncryptionConfigurationError(
                "BILLANATOMY_TOKEN_ENCRYPTION_KEY is not a valid Fernet key."
            ) from exc
        return raw_key

    if settings.environment != "development":
        raise EncryptionConfigurationError(
            "BILLANATOMY_TOKEN_ENCRYPTION_KEY must be configured in staging and production."
        )

    seed = _development_seed_material(settings)
    if seed is None:
        raise EncryptionConfigurationError(
            "Set BILLANATOMY_TOKEN_ENCRYPTION_KEY (or BILLANATOMY_JWT_SECRET in development) "
            "to encrypt OAuth tokens."
        )

    _warn_once(
        "fernet_dev_fallback",
        "BILLANATOMY_TOKEN_ENCRYPTION_KEY is not set; using derived development encryption key. "
        "Set BILLANATOMY_TOKEN_ENCRYPTION_KEY before production use.",
    )
    derived = _hkdf_derive(seed, info=_FERNET_KEY_INFO, length=32)
    return base64.urlsafe_b64encode(derived)


def encrypt_secret(plaintext: str, settings: Settings) -> str:
    """Encrypt a sensitive token string at rest using Fernet symmetric encryption."""
    if not plaintext:
        raise ValueError("Secret value cannot be blank")
    fernet = Fernet(resolve_fernet_key(settings))
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, settings: Settings) -> str:
    """Decrypt a Fernet-encrypted token string, raising TokenDecryptionError on failure."""
    if not ciphertext:
        raise TokenDecryptionError("Encrypted token payload is empty")
    fernet = Fernet(resolve_fernet_key(settings))
    try:
        return fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise TokenDecryptionError(
            "Stored OAuth token could not be decrypted with the current encryption key."
        ) from exc


def resolve_state_signing_key(settings: Settings) -> bytes:
    """Resolve the HMAC-SHA256 key used to sign OAuth CSRF state parameters."""
    jwt_secret = settings.jwt_secret.get_secret_value().strip()
    if jwt_secret:
        return _hkdf_derive(jwt_secret.encode("utf-8"), info=_STATE_SIGNING_INFO, length=32)

    if settings.environment != "development":
        raise EncryptionConfigurationError(
            "BILLANATOMY_JWT_SECRET must be configured in staging and production."
        )

    configured_fernet = settings.token_encryption_key.get_secret_value().strip()
    if configured_fernet:
        _warn_once(
            "state_dev_fallback_fernet",
            "BILLANATOMY_JWT_SECRET is not set; deriving development OAuth state signing key.",
        )
        return _hkdf_derive(configured_fernet.encode("utf-8"), info=_STATE_SIGNING_INFO, length=32)

    seed = _development_seed_material(settings)
    if seed is None:
        raise EncryptionConfigurationError(
            "Set BILLANATOMY_JWT_SECRET or BILLANATOMY_TOKEN_ENCRYPTION_KEY to sign OAuth state."
        )

    _warn_once(
        "state_dev_fallback_seed",
        "BILLANATOMY_JWT_SECRET is not set; using derived development OAuth state signing key.",
    )
    return _hkdf_derive(seed, info=_STATE_SIGNING_INFO, length=32)


def create_signed_state(
    nonce: str,
    settings: Settings,
    *,
    provider: str = "google_gmail",
    ttl_seconds: int | None = None,
    now_ts: int | None = None,
) -> str:
    """Create an HMAC-SHA256 signed OAuth state token with embedded nonce and expiration."""
    cleaned_nonce = nonce.strip()
    if not cleaned_nonce:
        raise ValueError("OAuth state nonce cannot be blank")

    ttl = ttl_seconds if ttl_seconds is not None else settings.oauth_state_ttl_seconds
    issued_at = int(time.time()) if now_ts is None else int(now_ts)
    payload = {
        "v": 1,
        "p": provider,
        "n": cleaned_nonce,
        "iat": issued_at,
        "exp": issued_at + ttl,
    }
    encoded_payload = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_key = resolve_state_signing_key(settings)
    signature = hmac.new(signing_key, encoded_payload.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded_payload}.{_b64url_encode(signature)}"


def verify_signed_state(
    state: str,
    settings: Settings,
    *,
    expected_provider: str = "google_gmail",
    now_ts: int | None = None,
) -> SignedStatePayload:
    """Verify signature, schema, provider, and expiration of a signed OAuth state token."""
    cleaned = state.strip()
    if not cleaned or cleaned.count(".") != 1:
        raise StateVerificationError("Malformed OAuth state parameter")

    encoded_payload, encoded_sig = cleaned.split(".", 1)
    if not encoded_payload or not encoded_sig:
        raise StateVerificationError("Malformed OAuth state parameter")

    signing_key = resolve_state_signing_key(settings)
    expected_sig = hmac.new(signing_key, encoded_payload.encode("ascii"), hashlib.sha256).digest()

    try:
        provided_sig = _b64url_decode(encoded_sig)
    except Exception as exc:
        raise StateVerificationError("Invalid OAuth state signature encoding") from exc

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise StateVerificationError("Invalid OAuth state signature")

    try:
        raw_payload = _b64url_decode(encoded_payload)
        payload = json.loads(raw_payload.decode("utf-8"))
    except Exception as exc:
        raise StateVerificationError("Corrupted OAuth state payload") from exc

    if not isinstance(payload, dict) or payload.get("v") != 1:
        raise StateVerificationError("Unsupported OAuth state version")

    provider = payload.get("p")
    nonce = payload.get("n")
    issued_at = payload.get("iat")
    expires_at = payload.get("exp")

    if provider != expected_provider:
        raise StateVerificationError("OAuth state provider mismatch")
    if not isinstance(nonce, str) or not nonce.strip():
        raise StateVerificationError("OAuth state nonce missing")
    if not isinstance(issued_at, int) or not isinstance(expires_at, int):
        raise StateVerificationError("OAuth state timestamps invalid")

    current_ts = int(time.time()) if now_ts is None else int(now_ts)
    if expires_at <= current_ts:
        raise StateVerificationError("OAuth state has expired")

    return SignedStatePayload(
        provider=provider,
        nonce=nonce,
        issued_at=issued_at,
        expires_at=expires_at,
    )
