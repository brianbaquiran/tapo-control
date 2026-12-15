"""Application configuration loaded from environment variables or `.env`."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


def _split_csv(value: str) -> list[str]:
    """Split a comma-separated string into stripped non-empty items."""
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    """Runtime settings for Tapo credentials, device IPs, and web server."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    tapo_username: str = ""
    tapo_password: str = ""
    tapo_plug_ips: str = ""
    tapo_hub_ips: str = ""
    tapo_discovery_target: str = "255.255.255.255"
    tapo_discovery_timeout_s: int = 5
    tapo_host: str = "127.0.0.1"
    tapo_port: int = 8000

    @property
    def plug_ips(self) -> list[str]:
        """Configured static IP addresses for smart plugs."""
        return _split_csv(self.tapo_plug_ips)

    @property
    def hub_ips(self) -> list[str]:
        """Configured static IP addresses for Tapo hubs."""
        return _split_csv(self.tapo_hub_ips)
