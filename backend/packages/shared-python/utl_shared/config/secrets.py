"""Pluggable secrets provider abstraction.

Two implementations ship with Phase 1:
- `EnvSecretsProvider`: reads from process environment (dev, CI).
- `VaultSecretsProvider`: skeleton that raises until wired up (prod placeholder).

The provider is chosen at boot via `SECRETS_PROVIDER=env|vault`. Additional adapters
(AWS Secrets Manager, GCP Secret Manager) plug into the same `Protocol`.
"""

from __future__ import annotations

import os
from typing import Protocol


class SecretsProvider(Protocol):
    """Return a secret value by logical name, or `None` if absent."""

    def get(self, name: str) -> str | None: ...


class EnvSecretsProvider:
    """Reads secrets straight from the process environment."""

    def get(self, name: str) -> str | None:
        return os.environ.get(name)


class VaultSecretsProvider:
    """Placeholder for HashiCorp Vault integration.

    Wired up in Phase 3+ (auth) when JWT signing keys move out of env. Constructing this
    provider requires `vault_addr` and `vault_token`; actual fetches raise `NotImplementedError`
    until the Vault client is added.
    """

    def __init__(self, vault_addr: str, vault_token: str) -> None:
        if not vault_addr or not vault_token:
            raise ValueError("Vault provider requires both address and token")
        self._addr = vault_addr
        self._token = vault_token

    def get(self, name: str) -> str | None:
        raise NotImplementedError("Vault secrets fetch not yet implemented")


def build_secrets_provider(
    provider: str,
    *,
    vault_addr: str | None = None,
    vault_token: str | None = None,
) -> SecretsProvider:
    """Factory chosen from `SharedSettings.secrets_provider`."""

    if provider == "env":
        return EnvSecretsProvider()
    if provider == "vault":
        if not vault_addr or not vault_token:
            raise ValueError("SECRETS_PROVIDER=vault requires VAULT_ADDR and VAULT_TOKEN")
        return VaultSecretsProvider(vault_addr, vault_token)
    raise ValueError(f"Unknown secrets provider: {provider!r}")
