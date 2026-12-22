"""Channel-scoped Qs event configuration."""

from dataclasses import dataclass

from .constants import ERUPTION_SECONDS
from .ping_settings import PingSettings


@dataclass(frozen=True, slots=True)
class Configuration:
    """Settings for one Qs event in a text channel."""

    channel_id: int
    role_id: int
    date: str
    message_id: int | None
    bases_message_id: int | None
    eruption_start: int = 0
    start_notified: bool = False
    end_notified: bool = False
    state: str = "active"
    ping_settings: PingSettings = PingSettings()
    hs_webhook_active: bool = False
    hs_corporation_name: str | None = None
    mission_enabled: bool = False
    mission_thread_id: int | None = None
    ice_planet_boost_enabled: bool = False
    ice_planet_boost_thread_id: int | None = None
    ice_planet_boost_message_id: int | None = None

    @property
    def eruption_end(self) -> int:
        """Return the fixed end after 24 elapsed hours."""
        return self.eruption_start + ERUPTION_SECONDS
