"""Unit tests for the Typer CLI commands."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from typer.testing import CliRunner

from tapo_control.cli import app
from tapo_control.models import (
    DeviceInventory,
    DiscoveredDevice,
    HubStatus,
    IrKeyInfo,
    IrRemoteInfo,
    PlugStatus,
    SensorReading,
)
from tapo_control.service import DeviceNotFoundError


def _sample_inventory() -> DeviceInventory:
    return DeviceInventory(
        plugs=[
            PlugStatus(
                device_id="p1",
                nickname="Smart Plug",
                model="P105",
                ip="192.168.0.100",
                is_on=True,
            )
        ],
        hubs=[
            HubStatus(
                device_id="h1",
                nickname="Tapo_H110",
                model="H110",
                ip="192.168.0.113",
                sensors=[
                    SensorReading(
                        device_id="s1",
                        nickname="Tapo T310",
                        model="T310",
                        hub_ip="192.168.0.113",
                        temperature=24.8,
                        temperature_unit="TemperatureUnit.Celsius",
                        humidity=44,
                        comfort_temp_exception=0.0,
                        comfort_humidity_exception=0,
                        status="Online",
                    )
                ],
                ir_remotes=[
                    IrRemoteInfo(
                        device_id="r1",
                        nickname="Fujitsu AC Remote Control",
                        model="AC",
                        hub_ip="192.168.0.113",
                        keys=[
                            IrKeyInfo(
                                id=-1,
                                name="64n9h7b0",
                                display_name="Cool 22 Auto",
                                pwm=26,
                            )
                        ],
                    )
                ],
            )
        ],
    )


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    @patch("tapo_control.cli.TapoService")
    def test_discover_table_and_json(self, mock_cls: MagicMock) -> None:
        service = mock_cls.return_value
        service.discover = AsyncMock(
            return_value=[
                DiscoveredDevice(
                    device_id="p1",
                    nickname="Smart Plug",
                    model="P105",
                    device_type="Plug",
                    ip="192.168.0.100",
                    port=80,
                )
            ]
        )

        res = self.runner.invoke(app, ["discover"])
        self.assertEqual(res.exit_code, 0)
        self.assertIn("Smart Plug", res.stdout)

        res_json = self.runner.invoke(app, ["discover", "--json"])
        self.assertEqual(res_json.exit_code, 0)
        self.assertIn('"nickname": "Smart Plug"', res_json.stdout)

    @patch("tapo_control.cli.TapoService")
    def test_status_table_and_json(self, mock_cls: MagicMock) -> None:
        service = mock_cls.return_value
        service.get_inventory = AsyncMock(return_value=_sample_inventory())

        res = self.runner.invoke(app, ["status"])
        self.assertEqual(res.exit_code, 0)
        self.assertIn("Smart Plug", res.stdout)
        self.assertIn("24.8°C", res.stdout)
        self.assertIn("Fujitsu AC Remote Control", res.stdout)

        res_json = self.runner.invoke(app, ["status", "--json"])
        self.assertEqual(res_json.exit_code, 0)
        self.assertIn("Tapo T310", res_json.stdout)

    @patch("tapo_control.cli.TapoService")
    def test_plug_on_off_toggle_and_invalid(self, mock_cls: MagicMock) -> None:
        service = mock_cls.return_value
        service.toggle_plug = AsyncMock(
            return_value=PlugStatus(
                device_id="p1",
                nickname="Smart Plug",
                model="P105",
                ip="192.168.0.100",
                is_on=False,
            )
        )
        service.set_plug_power = AsyncMock(
            return_value=PlugStatus(
                device_id="p1",
                nickname="Smart Plug",
                model="P105",
                ip="192.168.0.100",
                is_on=True,
            )
        )

        res_toggle = self.runner.invoke(app, ["plug", "Smart Plug", "toggle"])
        self.assertEqual(res_toggle.exit_code, 0)
        self.assertIn("OFF", res_toggle.stdout)

        res_on = self.runner.invoke(app, ["plug", "Smart Plug", "on"])
        self.assertEqual(res_on.exit_code, 0)
        self.assertIn("ON", res_on.stdout)

        res_bad = self.runner.invoke(app, ["plug", "Smart Plug", "blink"])
        self.assertEqual(res_bad.exit_code, 2)

    @patch("tapo_control.cli.TapoService")
    def test_ir_keys_and_send(self, mock_cls: MagicMock) -> None:
        service = mock_cls.return_value
        service.get_inventory = AsyncMock(return_value=_sample_inventory())
        service.send_ir_key = AsyncMock(return_value=None)

        res_keys = self.runner.invoke(app, ["ir", "keys", "Fujitsu AC Remote Control"])
        self.assertEqual(res_keys.exit_code, 0)
        self.assertIn("64n9h7b0", res_keys.stdout)
        self.assertIn("Cool 22 Auto", res_keys.stdout)

        res_missing = self.runner.invoke(app, ["ir", "keys", "No Such Remote"])
        self.assertEqual(res_missing.exit_code, 1)

        res_send = self.runner.invoke(
            app, ["ir", "send", "Fujitsu AC Remote Control", "64n9h7b0"]
        )
        self.assertEqual(res_send.exit_code, 0)
        self.assertIn("Sent '64n9h7b0'", res_send.stdout)

    @patch("tapo_control.cli.TapoService")
    def test_error_handling_exits_1(self, mock_cls: MagicMock) -> None:
        service = mock_cls.return_value
        service.set_plug_power = AsyncMock(side_effect=DeviceNotFoundError("not found"))
        res = self.runner.invoke(app, ["plug", "missing", "on"])
        self.assertEqual(res.exit_code, 1)
        self.assertIn("Error:", res.stdout)

    @patch("tapo_control.cli.uvicorn.run")
    @patch("tapo_control.cli.create_app")
    def test_serve_invokes_uvicorn(
        self, mock_create_app: MagicMock, mock_uvicorn_run: MagicMock
    ) -> None:
        res = self.runner.invoke(
            app, ["serve", "--host", "127.0.0.1", "--port", "9000"]
        )
        self.assertEqual(res.exit_code, 0)
        mock_create_app.assert_called_once()
        mock_uvicorn_run.assert_called_once()
