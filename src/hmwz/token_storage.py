"""Load the bot token from the environment or platform-specific storage."""

import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)
LEGACY_STORAGE_KEY = "HsBot"


class Token:
    """Resolve a bot token from supported local sources."""

    @property
    def windowsOS(self) -> str:
        """Return the registry path containing the token."""
        return rf"Software\{self.key}"

    @property
    def linuxOS(self) -> str:
        """Return the configuration-file path containing the token."""
        return str(Path.home() / ".config" / self.key.lower() / "config")

    def __init__(
        self,
        name: str = "HMWZ_BOT_TOKEN",
        key: str = "HmWz",
        fallback_names: tuple[str, ...] = ("WZ_BOT_TOKEN",),
    ):
        """
        Configure the environment variable and storage key used for lookup.

        Args:
            name: Environment variable and value name for the token.
            key: Windows registry and Linux configuration directory key.
            fallback_names: Legacy environment and storage value names.
        """
        self.name: str = name
        self.key: str = key
        self.fallback_names = tuple(
            dict.fromkeys(
                fallback_name
                for fallback_name in fallback_names
                if fallback_name != name
            )
        )

    def _names(self) -> tuple[str, ...]:
        return (self.name, *self.fallback_names)

    def _storage_keys(self) -> tuple[str, ...]:
        if self.key == "HmWz":
            return self.key, LEGACY_STORAGE_KEY
        return (self.key,)

    def get_linux_token(self) -> str | None:
        """
        Read the token from the Linux configuration file.

        The file uses one ``NAME=value`` entry per line.

        Returns:
            The configured token, or ``None`` if it is unavailable.
        """
        for key in self._storage_keys():
            config_path = Path.home() / ".config" / key.lower() / "config"
            if not config_path.exists():
                continue
            try:
                with config_path.open(encoding="utf-8") as f:
                    entries = {}
                    for line in f:
                        key, separator, value = line.partition("=")
                        if separator:
                            entries[key] = value.strip()
                    for name in self._names():
                        if token := entries.get(name):
                            logger.info("Bot token loaded from config file")
                            return token
            except OSError as error:
                logger.warning("Failed to read config file: %s", error)
        return None

    def get_windows_token(self) -> str | None:
        """
        Read the token from the current user's Windows registry.

        Returns:
            The configured token, or ``None`` if it is unavailable.
        """
        try:
            import winreg

            for key in self._storage_keys():
                try:
                    with winreg.OpenKey(
                        winreg.HKEY_CURRENT_USER,
                        rf"Software\{key}",
                        0,
                        winreg.KEY_READ,
                    ) as reg_key:
                        for name in self._names():
                            try:
                                token, _ = winreg.QueryValueEx(reg_key, name)
                            except (FileNotFoundError, OSError):
                                continue
                            logger.info("Bot token loaded from Windows Registry")
                            return str(token)
                except (FileNotFoundError, OSError):
                    continue
        except ImportError:
            return None
        return None

    def get_environment_token(self) -> str | None:
        """
        Read the token from its configured environment variable.

        Returns:
            The environment value, or ``None`` if it is not set.
        """
        for name in self._names():
            if token := os.getenv(name):
                return token
        return None

    def get(self) -> str | None:
        """
        Resolve the token from the environment or platform-specific storage.

        Returns:
            The first available token, or ``None`` if no source has one.
        """
        token = self.get_environment_token()
        if token:
            return token

        if sys.platform == "win32":
            token = self.get_windows_token()
            if token:
                return token

        if sys.platform in ("linux", "darwin"):
            token = self.get_linux_token()
            if token:
                return token

        logger.error("No bot token found!")
        logger.error(
            f"Please set {self.name} environment variable or run install script to configure token."
        )
        return None
