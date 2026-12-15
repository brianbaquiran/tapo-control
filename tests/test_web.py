"""Tests for the FastAPI web server and REST API."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from tapo_control.models import (
    DeviceInventory,
    HubStatus,
    IrKeyInfo,
    IrRemoteInfo,
    PlugStatus,
    SensorReading,
)
from tapo_control.service import DeviceNotFoundError, TapoConfigError, TapoService
from tapo_control.web import create_app


class WebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_service = MagicMock(spec=TapoService)
        self.app = create_app(service=self.mock_service)
        self.client = TestClient(self.app)

    def test_index_serves_html(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Tapo Local Control", res.text)

    def test_health(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_get_devices(self) -> None:
        self.mock_service.get_inventory = AsyncMock(
            return_value=DeviceInventory(
                plugs=[
                    PlugStatus(
                        device_id="p1",
                        nickname="Desk Plug",
                        model="P110",
                        ip="192.168.1.50",
                        is_on=True,
                        current_power_mw=5000,
                    )
                ],
                hubs=[
                    HubStatus(
                        device_id="h1",
                        nickname="Hub",
                        model="H110",
                        ip="192.168.1.60",
                        sensors=[
                            SensorReading(
                                device_id="s1",
                                nickname="Room",
                                model="T310",
                                hub_ip="192.168.1.60",
                                temperature=22.4,
                                temperature_unit="Celsius",
                                humidity=45,
                                comfort_temp_exception=0.0,
                                comfort_humidity_exception=0,
                                status="Online",
                            )
                        ],
                        ir_remotes=[
                            IrRemoteInfo(
                                device_id="r1",
                                nickname="Fujitsu AC",
                                model="AC",
                                hub_ip="192.168.1.60",
                                keys=[
                                    IrKeyInfo(
                                        id=1,
                                        name="POWER_ON",
                                        display_name="POWE",
                                        pwm=38,
                                    )
                                ],
                            )
                        ],
                    )
                ],
            )
        )
        res = self.client.get("/api/devices")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["plugs"][0]["nickname"], "Desk Plug")
        self.assertEqual(body["hubs"][0]["sensors"][0]["temperature"], 22.4)

    def test_missing_config_returns_503(self) -> None:
        self.mock_service.get_inventory = AsyncMock(
            side_effect=TapoConfigError("missing creds")
        )
        res = self.client.get("/api/devices")
        self.assertEqual(res.status_code, 503)

    def test_plug_toggle_and_404(self) -> None:
        self.mock_service.toggle_plug = AsyncMock(
            return_value=PlugStatus(
                device_id="p1",
                nickname="Desk Plug",
                model="P110",
                ip="192.168.1.50",
                is_on=False,
            )
        )
        res = self.client.post("/api/plugs/p1/toggle")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["is_on"])

        self.mock_service.set_plug_power = AsyncMock(
            side_effect=DeviceNotFoundError("not found")
        )
        res_404 = self.client.post("/api/plugs/missing/on")
        self.assertEqual(res_404.status_code, 404)

    def test_send_ir_key(self) -> None:
        self.mock_service.send_ir_key = AsyncMock(return_value=None)
        res = self.client.post("/api/ir/r1/send", json={"key_name": "POWER_ON"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "sent")
