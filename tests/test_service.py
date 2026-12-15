"""Unit tests for TapoService using mocked Tapo handlers."""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from tapo import DiscoveryResult
from tapo.responses import IrRemoteResult, T31XResult

from tapo_control.config import Settings
from tapo_control.service import DeviceNotFoundError, TapoConfigError, TapoService


class _AsyncDiscoveryStream:
    """Async iterator yielding fake MaybeDiscoveryResult objects."""

    def __init__(self, items: list[Any]) -> None:
        self._items = items
        self._index = 0

    def __aiter__(self) -> _AsyncDiscoveryStream:
        return self

    async def __anext__(self) -> Any:
        if self._index >= len(self._items):
            raise StopAsyncIteration
        item = self._items[self._index]
        self._index += 1
        return item


def _make_maybe(result: Any) -> MagicMock:
    maybe = MagicMock()
    maybe.get.return_value = result
    return maybe


def _make_plug_discovery(
    *,
    device_id: str = "plug-1",
    nickname: str = "Desk Plug",
    model: str = "P110",
    ip: str = "192.168.1.50",
    is_on: bool = True,
    energy: bool = True,
) -> MagicMock:
    spec = DiscoveryResult.PlugEnergyMonitoring if energy else DiscoveryResult.Plug
    handler = MagicMock()
    handler.get_device_info = AsyncMock(
        return_value=MagicMock(
            device_id=device_id,
            nickname=nickname,
            model=model,
            device_on=is_on,
        )
    )
    handler.on = AsyncMock()
    handler.off = AsyncMock()
    if energy:
        handler.get_energy_usage = AsyncMock(
            return_value=MagicMock(
                current_power=12500,
                today_energy=340,
                month_energy=4200,
            )
        )

    result = MagicMock(spec=spec)
    result.device_id = device_id
    result.nickname = nickname
    result.model = model
    result.device_type = "PlugEnergyMonitoring" if energy else "Plug"
    result.address = (ip, 80)
    result.handler = handler
    return result


def _make_hub_ir_discovery(
    *,
    device_id: str = "hub-1",
    nickname: str = "Living Room Hub",
    model: str = "H110",
    ip: str = "192.168.1.60",
) -> tuple[MagicMock, MagicMock]:
    sensor = MagicMock(spec=T31XResult)
    sensor.device_id = "sensor-1"
    sensor.nickname = "Room Sensor"
    sensor.model = "T310"
    sensor.current_temperature = 23.5
    sensor.temperature_unit = "TemperatureUnit.Celsius"
    sensor.current_humidity = 48
    sensor.current_temperature_exception = 0.0
    sensor.current_humidity_exception = 0
    sensor.status = "Status.Online"

    key_on = MagicMock()
    key_on.id = 1
    key_on.name = "POWER_ON"
    key_on.display_name = "POWE"
    key_on.pwm = 38

    remote = MagicMock(spec=IrRemoteResult)
    remote.device_id = "ir-ac-1"
    remote.nickname = "Fujitsu AC"
    remote.model = "AC"
    key_list = [key_on]
    remote.key_list = key_list

    ir_handler = MagicMock()
    ir_handler.send_key_by_name = AsyncMock()

    handler = MagicMock()
    handler.get_device_info = AsyncMock(
        return_value=MagicMock(
            device_id=device_id,
            nickname=nickname,
            model=model,
        )
    )
    handler.get_child_device_list = AsyncMock(return_value=[sensor, remote])
    handler.ir_remote_unchecked = AsyncMock(return_value=ir_handler)

    result = MagicMock(spec=DiscoveryResult.HubIr)
    result.device_id = device_id
    result.nickname = nickname
    result.model = model
    result.device_type = "HubIr"
    result.address = (ip, 80)
    result.handler = handler
    return result, ir_handler


class TapoServiceTests(unittest.IsolatedAsyncioTestCase):
    def _service_with_results(self, items: list[Any]) -> TapoService:
        client = MagicMock()
        client.discover_devices = AsyncMock(
            side_effect=lambda *_args, **_kwargs: _AsyncDiscoveryStream(
                [_make_maybe(i) for i in items]
            )
        )
        settings = Settings(
            tapo_username="user@example.com",
            tapo_password="secret",
            tapo_plug_ips="",
            tapo_hub_ips="",
        )
        return TapoService(
            settings=settings,
            client_factory=lambda _u, _p: client,
        )

    async def test_missing_credentials_raises(self) -> None:
        service = TapoService(settings=Settings(tapo_username="", tapo_password=""))
        with self.assertRaises(TapoConfigError):
            await service.discover()

    async def test_discover_deduplicates_by_device_id(self) -> None:
        plug = _make_plug_discovery()
        service = self._service_with_results([plug, plug])
        devices = await service.discover()
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].nickname, "Desk Plug")

    async def test_get_inventory_returns_plugs_sensors_and_remotes(self) -> None:
        plug = _make_plug_discovery(energy=True)
        hub, _ = _make_hub_ir_discovery()
        service = self._service_with_results([plug, hub])

        inv = await service.get_inventory()
        self.assertEqual(len(inv.plugs), 1)
        self.assertEqual(inv.plugs[0].current_power_mw, 12500)
        self.assertEqual(len(inv.hubs), 1)
        self.assertEqual(inv.hubs[0].sensors[0].temperature, 23.5)
        self.assertEqual(inv.hubs[0].ir_remotes[0].nickname, "Fujitsu AC")
        self.assertEqual(inv.hubs[0].ir_remotes[0].keys[0].name, "POWER_ON")

    async def test_toggle_plug_calls_off_when_on(self) -> None:
        plug = _make_plug_discovery(is_on=True, energy=False)
        service = self._service_with_results([plug])
        await service.toggle_plug("desk plug")
        plug.handler.off.assert_awaited_once()

    async def test_unknown_plug_raises(self) -> None:
        service = self._service_with_results([])
        with self.assertRaises(DeviceNotFoundError):
            await service.set_plug_power("nonexistent", on=True)

    async def test_send_ir_key_dispatches_to_remote(self) -> None:
        hub, ir_handler = _make_hub_ir_discovery()
        service = self._service_with_results([hub])
        await service.send_ir_key("Fujitsu AC", "POWER_ON")
        ir_handler.send_key_by_name.assert_awaited_once_with("POWER_ON")

    async def test_unknown_ir_remote_raises(self) -> None:
        hub, _ = _make_hub_ir_discovery()
        service = self._service_with_results([hub])
        with self.assertRaises(DeviceNotFoundError):
            await service.send_ir_key("Missing Remote", "POWER_ON")
