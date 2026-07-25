"""Configuration primitives for UTL-WhatsAgent services."""

from utl_shared.config.secrets import (
    EnvSecretsProvider,
    SecretsProvider,
    VaultSecretsProvider,
    build_secrets_provider,
)
from utl_shared.config.settings import (
    BaseServiceSettings,
    DatastoreSettings,
    ObjectStoreSettings,
    ObservabilitySettings,
    SharedSettings,
    get_shared_settings,
)

__all__ = [
    "BaseServiceSettings",
    "DatastoreSettings",
    "EnvSecretsProvider",
    "ObjectStoreSettings",
    "ObservabilitySettings",
    "SecretsProvider",
    "SharedSettings",
    "VaultSecretsProvider",
    "build_secrets_provider",
    "get_shared_settings",
]
