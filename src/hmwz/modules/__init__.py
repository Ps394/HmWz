"""Guild-scoped module management and reusable module services."""

from .manager import Manager
from .protocols import (
    AccountProvider,
    ApplicationContext,
    Contribution,
    ModuleDescriptor,
    ModuleProtocol,
    Modules,
    ModuleType,
)
from .registry import (
    REGISTRY,
    ModuleConfigurationError,
    ModuleRegistry,
    bootstrap_modules,
)

__all__ = [
    "AccountProvider",
    "ApplicationContext",
    "Contribution",
    "Manager",
    "ModuleConfigurationError",
    "ModuleDescriptor",
    "ModuleProtocol",
    "ModuleRegistry",
    "ModuleType",
    "Modules",
    "REGISTRY",
    "bootstrap_modules",
]
