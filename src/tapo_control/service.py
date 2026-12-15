"""Async service layer for discovering and controlling Tapo devices."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, cast

from tapo import ApiClient, DiscoveryResult
from tapo.responses import IrRemoteResult, T31XResult

from .config import Settings
from .models import (
    DeviceInventory,
    DiscoveredDevice,
    HubStatus,
    IrKeyInfo,
    IrRemoteInfo,
    PlugStatus,
    SensorReading,
)


class TapoConfigError(RuntimeError):
    """Raised when required Tapo configuration is missing."""


class DeviceNotFoundError(LookupError):
    """Raised when a requested plug, hub, or IR remote cannot be found."""


class ApiClientProtocol(Protocol):
    """Minimal protocol satisfied by `tapo.ApiClient` for testing."""

    async def discover_devices(self, target: str, timeout_s: int = 10) -> Any:
        """Discover devices at a unicast or broadcast target."""


def _default_client_factory(username: str, password: str) -> ApiClientProtocol:
    return cast(ApiClientProtocol, ApiClient(username, password))


def _matches_identifier(
    identifier: str,
    *,
    device_id: str,
    nickname: str,
    ip: str | None = None,
) -> bool:
    needle = identifier.strip().lower()
    if device_id.lower() == needle or nickname.strip().lower() == needle:
        return True
    return ip is not None and ip.lower() == needle


def _ir_remote_to_info(item: IrRemoteResult, hub_ip: str) -> IrRemoteInfo:
    return IrRemoteInfo(
        device_id=item.device_id,
        nickname=item.nickname,
        model=item.model,
        hub_ip=hub_ip,
        keys=[
            IrKeyInfo(
                id=k.id,
                name=k.name,
                display_name=k.display_name,
                pwm=k.pwm,
            )
            for k in item.key_list
        ],
    )


def _t31x_to_reading(item: T31XResult, hub_ip: str) -> SensorReading:
    unit = str(item.temperature_unit).split(".")[-1]
    status = str(item.status).split(".")[-1]
    return SensorReading(
        device_id=item.device_id,
        nickname=item.nickname,
        model=item.model,
        hub_ip=hub_ip,
        temperature=item.current_temperature,
        temperature_unit=unit,
        humidity=item.current_humidity,
        comfort_temp_exception=item.current_temperature_exception,
        comfort_humidity_exception=item.current_humidity_exception,
        status=status,
    )


async def _build_plug_status(
    handler: Any,
    ip: str,
    *,
    energy_monitoring: bool,
) -> PlugStatus:
    info = await handler.get_device_info()
    current_power_mw: int | None = None
    today_energy_wh: int | None = None
    month_energy_wh: int | None = None
    if energy_monitoring:
        usage = await handler.get_energy_usage()
        current_power_mw = usage.current_power
        today_energy_wh = usage.today_energy
        month_energy_wh = usage.month_energy

    return PlugStatus(
        device_id=info.device_id,
        nickname=info.nickname,
        model=info.model,
        ip=ip,
        is_on=info.device_on,
        current_power_mw=current_power_mw,
        today_energy_wh=today_energy_wh,
        month_energy_wh=month_energy_wh,
    )


async def _build_hub_status(handler: Any, ip: str) -> HubStatus:
    info = await handler.get_device_info()
    children = await handler.get_child_device_list()
    sensors: list[SensorReading] = []
    ir_remotes: list[IrRemoteInfo] = []

    for child in children:
        if isinstance(child, T31XResult):
            sensors.append(_t31x_to_reading(child, ip))
        elif isinstance(child, IrRemoteResult):
            ir_remotes.append(_ir_remote_to_info(child, ip))

    return HubStatus(
        device_id=info.device_id,
        nickname=info.nickname,
        model=info.model,
        ip=ip,
        sensors=sensors,
        ir_remotes=ir_remotes,
    )


class TapoService:
    """High-level async interface to local Tapo plugs, hubs, sensors, and IR remotes."""

    def __init__(
        self,
        settings: Settings | None = None,
        client_factory: Callable[[str, str], ApiClientProtocol] | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self._client_factory = client_factory or _default_client_factory

    def _create_client(self) -> ApiClientProtocol:
        if not self.settings.tapo_username or not self.settings.tapo_password:
            raise TapoConfigError(
                "TAPO_USERNAME and TAPO_PASSWORD must be set in the environment or .env"
            )
        return self._client_factory(
            self.settings.tapo_username,
            self.settings.tapo_password,
        )

    async def _collect_discovery_results(
        self,
        targets: list[str],
        timeout_s: int,
    ) -> list[Any]:
        client = self._create_client()
        seen_ids: set[str] = set()
        results: list[Any] = []

        for target in targets:
            stream = await client.discover_devices(target, timeout_s=timeout_s)
            async for maybe_result in stream:
                try:
                    result = maybe_result.get()
                except Exception:
                    continue
                if result.device_id in seen_ids:
                    continue
                seen_ids.add(result.device_id)
                results.append(result)

        return results

    def _default_targets(self) -> list[str]:
        configured = [*self.settings.plug_ips, *self.settings.hub_ips]
        if configured:
            return list(dict.fromkeys(configured))
        return [self.settings.tapo_discovery_target]

    async def discover(
        self,
        target: str | None = None,
        timeout_s: int | None = None,
    ) -> list[DiscoveredDevice]:
        """Discover Tapo devices on the local network."""
        targets = [target] if target else [self.settings.tapo_discovery_target]
        timeout = timeout_s or self.settings.tapo_discovery_timeout_s
        raw_results = await self._collect_discovery_results(targets, timeout)

        devices: list[DiscoveredDevice] = []
        for item in raw_results:
            ip, port = item.address
            devices.append(
                DiscoveredDevice(
                    device_id=item.device_id,
                    nickname=item.nickname,
                    model=item.model,
                    device_type=str(item.device_type).split(".")[-1],
                    ip=ip,
                    port=port,
                )
            )
        return devices

    async def get_inventory(self) -> DeviceInventory:
        """Fetch current status for all configured or discovered plugs and hubs."""
        targets = self._default_targets()
        raw_results = await self._collect_discovery_results(
            targets, self.settings.tapo_discovery_timeout_s
        )

        plugs: list[PlugStatus] = []
        hubs: list[HubStatus] = []

        for item in raw_results:
            ip, _ = item.address
            if isinstance(item, DiscoveryResult.PlugEnergyMonitoring):
                plugs.append(
                    await _build_plug_status(item.handler, ip, energy_monitoring=True)
                )
            elif isinstance(item, DiscoveryResult.Plug):
                plugs.append(
                    await _build_plug_status(item.handler, ip, energy_monitoring=False)
                )
            elif isinstance(item, DiscoveryResult.HubIr | DiscoveryResult.Hub):
                hubs.append(await _build_hub_status(item.handler, ip))

        return DeviceInventory(plugs=plugs, hubs=hubs)

    async def _find_plug(self, identifier: str) -> tuple[Any, str, bool]:
        targets = (
            list(dict.fromkeys(self.settings.plug_ips))
            if self.settings.plug_ips
            else [self.settings.tapo_discovery_target]
        )
        raw_results = await self._collect_discovery_results(
            targets, self.settings.tapo_discovery_timeout_s
        )
        for item in raw_results:
            if not isinstance(
                item, DiscoveryResult.Plug | DiscoveryResult.PlugEnergyMonitoring
            ):
                continue
            ip, _ = item.address
            if _matches_identifier(
                identifier,
                device_id=item.device_id,
                nickname=item.nickname,
                ip=ip,
            ):
                is_energy = isinstance(item, DiscoveryResult.PlugEnergyMonitoring)
                return item.handler, ip, is_energy
        raise DeviceNotFoundError(f"Smart plug not found: {identifier}")

    async def set_plug_power(self, identifier: str, *, on: bool) -> PlugStatus:
        """Turn a smart plug on or off and return its updated status."""
        handler, ip, is_energy = await self._find_plug(identifier)
        if on:
            await handler.on()
        else:
            await handler.off()
        return await _build_plug_status(handler, ip, energy_monitoring=is_energy)

    async def toggle_plug(self, identifier: str) -> PlugStatus:
        """Toggle a smart plug's power state and return its updated status."""
        handler, ip, is_energy = await self._find_plug(identifier)
        info = await handler.get_device_info()
        if info.device_on:
            await handler.off()
        else:
            await handler.on()
        return await _build_plug_status(handler, ip, energy_monitoring=is_energy)

    async def send_ir_key(self, remote_identifier: str, key_name: str) -> None:
        """Send a named IR key via an H110 hub's virtual remote."""
        targets = (
            list(dict.fromkeys(self.settings.hub_ips))
            if self.settings.hub_ips
            else [self.settings.tapo_discovery_target]
        )
        raw_results = await self._collect_discovery_results(
            targets, self.settings.tapo_discovery_timeout_s
        )

        for item in raw_results:
            if not isinstance(item, DiscoveryResult.HubIr):
                continue
            children = await item.handler.get_child_device_list()
            for child in children:
                if not isinstance(child, IrRemoteResult):
                    continue
                if _matches_identifier(
                    remote_identifier,
                    device_id=child.device_id,
                    nickname=child.nickname,
                ):
                    remote = await item.handler.ir_remote_unchecked(child.device_id)
                    await remote.send_key_by_name(key_name)
                    return

        raise DeviceNotFoundError(f"IR remote not found: {remote_identifier}")
