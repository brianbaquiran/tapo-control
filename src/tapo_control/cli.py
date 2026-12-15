"""Typer CLI for discovering, inspecting, and controlling local Tapo devices."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Coroutine
from typing import Annotated, Any, TypeVar

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from .config import Settings
from .models import IrRemoteInfo
from .service import (
    DeviceNotFoundError,
    TapoConfigError,
    TapoService,
    _matches_identifier,
)
from .web import create_app

app = typer.Typer(help="Control local Tapo plugs, hubs, sensors, and IR remotes.")
ir_app = typer.Typer(help="Inspect and send commands to paired IR remotes.")
app.add_typer(ir_app, name="ir")

console = Console()


_T = TypeVar("_T")


def _run_or_exit(coro: Coroutine[Any, Any, _T]) -> _T:
    try:
        return asyncio.run(coro)
    except (TapoConfigError, DeviceNotFoundError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc


@app.command()
def discover(
    target: Annotated[str | None, typer.Option(help="Broadcast or unicast IP")] = None,
    timeout: Annotated[int, typer.Option(help="Discovery timeout in seconds")] = 5,
    as_json: Annotated[bool, typer.Option("--json", help="Output JSON")] = False,
) -> None:
    """Discover Tapo devices on the local network."""
    service = TapoService()
    devices = _run_or_exit(service.discover(target=target, timeout_s=timeout))

    if as_json:
        console.print_json(json.dumps([d.model_dump() for d in devices]))
        return

    table = Table(title="Discovered Tapo Devices")
    table.add_column("Nickname")
    table.add_column("Model")
    table.add_column("Type")
    table.add_column("IP")
    table.add_column("Device ID")
    for dev in devices:
        table.add_row(dev.nickname, dev.model, dev.device_type, dev.ip, dev.device_id)
    console.print(table)


@app.command()
def status(
    as_json: Annotated[bool, typer.Option("--json", help="Output JSON")] = False,
) -> None:
    """Show status of smart plugs, hub sensors, and paired IR remotes."""
    service = TapoService()
    inventory = _run_or_exit(service.get_inventory())

    if as_json:
        console.print_json(inventory.model_dump_json())
        return

    if inventory.plugs:
        plug_table = Table(title="Smart Plugs")
        plug_table.add_column("Nickname")
        plug_table.add_column("Model")
        plug_table.add_column("IP")
        plug_table.add_column("State")
        plug_table.add_column("Power (W)")
        for plug in inventory.plugs:
            power = (
                f"{plug.current_power_mw / 1000:.1f}"
                if plug.current_power_mw is not None
                else "-"
            )
            plug_table.add_row(
                plug.nickname,
                plug.model,
                plug.ip,
                "ON" if plug.is_on else "OFF",
                power,
            )
        console.print(plug_table)

    for hub in inventory.hubs:
        if hub.sensors:
            sensor_table = Table(title=f"Sensors ({hub.nickname} @ {hub.ip})")
            sensor_table.add_column("Nickname")
            sensor_table.add_column("Model")
            sensor_table.add_column("Temp")
            sensor_table.add_column("Humidity")
            sensor_table.add_column("Status")
            for sensor in hub.sensors:
                unit = "°C" if "Celsius" in sensor.temperature_unit else "°F"
                sensor_table.add_row(
                    sensor.nickname,
                    sensor.model,
                    f"{sensor.temperature:.1f}{unit}",
                    f"{sensor.humidity}%",
                    sensor.status,
                )
            console.print(sensor_table)

        if hub.ir_remotes:
            ir_table = Table(title=f"IR Remotes ({hub.nickname} @ {hub.ip})")
            ir_table.add_column("Nickname")
            ir_table.add_column("Appliance")
            ir_table.add_column("Keys")
            ir_table.add_column("Device ID")
            for remote in hub.ir_remotes:
                ir_table.add_row(
                    remote.nickname,
                    remote.model,
                    str(len(remote.keys)),
                    remote.device_id,
                )
            console.print(ir_table)


@app.command()
def plug(
    identifier: Annotated[str, typer.Argument(help="Plug nickname, device ID, or IP")],
    action: Annotated[str, typer.Argument(help="on, off, or toggle")],
) -> None:
    """Turn a smart plug on, off, or toggle it."""
    normalized = action.strip().lower()
    if normalized not in {"on", "off", "toggle"}:
        console.print("[red]Action must be 'on', 'off', or 'toggle'.[/red]")
        raise typer.Exit(code=2)

    service = TapoService()
    if normalized == "toggle":
        result = _run_or_exit(service.toggle_plug(identifier))
    else:
        result = _run_or_exit(
            service.set_plug_power(identifier, on=(normalized == "on"))
        )
    console.print(f"{result.nickname}: {'ON' if result.is_on else 'OFF'}")


@ir_app.command("keys")
def ir_keys(
    remote: Annotated[str, typer.Argument(help="IR remote nickname or device ID")],
) -> None:
    """List all IR key names stored on a paired remote."""
    service = TapoService()
    inventory = _run_or_exit(service.get_inventory())

    matched: IrRemoteInfo | None = None
    for hub in inventory.hubs:
        for item in hub.ir_remotes:
            if _matches_identifier(
                remote, device_id=item.device_id, nickname=item.nickname
            ):
                matched = item
                break
        if matched is not None:
            break

    if matched is None:
        console.print(f"[red]Error:[/red] IR remote not found: {remote}")
        raise typer.Exit(code=1)

    table = Table(title=f"IR Keys: {matched.nickname} ({matched.model})")
    table.add_column("Name (use for send)")
    table.add_column("Display Label")
    table.add_column("PWM (kHz)")
    for key in matched.keys:
        table.add_row(key.name, key.display_name, str(key.pwm))
    console.print(table)


@ir_app.command("send")
def ir_send(
    remote: Annotated[str, typer.Argument(help="IR remote nickname or device ID")],
    key_name: Annotated[str, typer.Argument(help="Exact key name from 'ir keys'")],
) -> None:
    """Send a stored IR key command via the hub."""
    service = TapoService()
    _run_or_exit(service.send_ir_key(remote, key_name))
    console.print(f"Sent '{key_name}' to '{remote}'.")


@app.command()
def serve(
    host: Annotated[str | None, typer.Option(help="Bind host")] = None,
    port: Annotated[int | None, typer.Option(help="Bind port")] = None,
) -> None:
    """Start the local FastAPI web dashboard and REST API."""
    settings = Settings()
    fastapi_app = create_app(TapoService(settings=settings))
    uvicorn.run(
        fastapi_app,
        host=host or settings.tapo_host,
        port=port or settings.tapo_port,
    )


def main() -> None:
    """CLI entrypoint."""
    app()
