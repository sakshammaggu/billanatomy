"""Unit tests for Fernet token encryption and HMAC-signed OAuth CSRF state."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.config import Settings
from app.utils.crypto import (
    EncryptionConfigurationError,
    StateVerificationError,
    TokenDecryptionError,
    create_signed_state,
    decrypt_secret,
    encrypt_secret,
    verify_signed_state,
)


def test_encrypt_and_decrypt_secret_roundtrip() -> None:
    """Secrets encrypted with Fernet roundtrip cleanly and fail with a rotated key."""
    key_a = Fernet.generate_key().decode("ascii")
    key_b = Fernet.generate_key().decode("ascii")
    settings_a = Settings(_env_file=None, token_encryption_key=key_a)
    settings_b = Settings(_env_file=None, token_encryption_key=key_b)

    ciphertext = encrypt_secret("refresh-token-xyz", settings_a)
    assert "refresh-token-xyz" not in ciphertext
    assert decrypt_secret(ciphertext, settings_a) == "refresh-token-xyz"

    with pytest.raises(TokenDecryptionError):
        decrypt_secret(ciphertext, settings_b)


def test_production_requires_explicit_secrets() -> None:
    """Staging and production reject implicit development secret derivation."""
    prod_missing_key = Settings(
        _env_file=None,
        environment="production",
        google_client_id="cid",
        google_client_secret="csec",
    )
    with pytest.raises(EncryptionConfigurationError, match="BILLANATOMY_TOKEN_ENCRYPTION_KEY"):
        encrypt_secret("secret", prod_missing_key)

    prod_missing_jwt = Settings(
        _env_file=None,
        environment="production",
        token_encryption_key=Fernet.generate_key().decode("ascii"),
    )
    with pytest.raises(EncryptionConfigurationError, match="BILLANATOMY_JWT_SECRET"):
        create_signed_state("nonce-1234", prod_missing_jwt)


def test_signed_state_verification_checks_signature_provider_and_expiry() -> None:
    """HMAC-signed OAuth state rejects tampering, wrong provider, and expiration."""
    settings = Settings(
        _env_file=None,
        environment="development",
        jwt_secret="dev-jwt-secret-value",
    )
    token = create_signed_state(
        "random-nonce-42",
        settings,
        provider="google_gmail",
        ttl_seconds=600,
        now_ts=1_700_000_000,
    )
    verified = verify_signed_state(
        token,
        settings,
        expected_provider="google_gmail",
        now_ts=1_700_000_100,
    )
    assert verified.nonce == "random-nonce-42"
    assert verified.provider == "google_gmail"

    with pytest.raises(StateVerificationError, match="expired"):
        verify_signed_state(token, settings, now_ts=1_700_000_700)

    with pytest.raises(StateVerificationError, match="provider mismatch"):
        verify_signed_state(
            token,
            settings,
            expected_provider="other_provider",
            now_ts=1_700_000_100,
        )

    tampered = f"{token[:-2]}aa"
    with pytest.raises(StateVerificationError):
        verify_signed_state(tampered, settings, now_ts=1_700_000_100)
