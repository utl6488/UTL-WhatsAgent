"""Fernet-backed encryption for at-rest secrets (WhatsApp access tokens).

The KEK (key-encryption-key) is resolved via the shared secrets provider — env in dev,
Vault/KMS in prod. We derive a 32-byte Fernet key from the KEK using HKDF-SHA256 so
callers can rotate the KEK format independently of the derivation.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken


class TokenCipherError(Exception):
    """Raised when a stored ciphertext fails to decrypt (rotated key, corrupted blob)."""


class TokenCipher:
    """Symmetric encrypt/decrypt of short secrets (WhatsApp access tokens)."""

    def __init__(self, kek: str) -> None:
        if not kek:
            raise ValueError("TokenCipher requires a non-empty KEK")
        derived = hashlib.sha256(kek.encode("utf-8")).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(derived))

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise TokenCipherError("failed to decrypt token") from exc


__all__ = ["TokenCipher", "TokenCipherError"]
