"""Typed domain and API response models for Tapo devices."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DiscoveredDevice(BaseModel):
    """Summary of a Tapo device found via LAN discovery."""

    device_id: str
    nickname: str
    model: str
    device_type: str
    ip: str
    port: int


class PlugStatus(BaseModel):
    """Current state and optional energy metrics for a Tapo smart plug."""

    device_id: str
    nickname: str
    model: str
    ip: str
    is_on: bool
    current_power_mw: int | None = None
    today_energy_wh: int | None = None
    month_energy_wh: int | None = None


class SensorReading(BaseModel):
    """Temperature and humidity reading from a T310/T315 hub child sensor."""

    device_id: str
    nickname: str
    model: str
    hub_ip: str
    temperature: float
    temperature_unit: str
    humidity: int
    comfort_temp_exception: float
    comfort_humidity_exception: int
    status: str


class IrKeyInfo(BaseModel):
    """A single IR command key stored on a hub's virtual IR remote."""

    id: int
    name: str
    display_name: str
    pwm: int


class IrRemoteInfo(BaseModel):
    """A virtual IR remote paired with an H110 IR hub."""

    device_id: str
    nickname: str
    model: str
    hub_ip: str
    keys: list[IrKeyInfo] = Field(default_factory=list)


class HubStatus(BaseModel):
    """Status of a Tapo hub and its paired sensors and IR remotes."""

    device_id: str
    nickname: str
    model: str
    ip: str
    sensors: list[SensorReading] = Field(default_factory=list)
    ir_remotes: list[IrRemoteInfo] = Field(default_factory=list)


class DeviceInventory(BaseModel):
    """Full inventory of plugs, hubs, sensors, and IR remotes."""

    plugs: list[PlugStatus] = Field(default_factory=list)
    hubs: list[HubStatus] = Field(default_factory=list)


class IrSendRequest(BaseModel):
    """Payload to trigger a named IR key on a virtual remote."""

    key_name: str = Field(min_length=1)
