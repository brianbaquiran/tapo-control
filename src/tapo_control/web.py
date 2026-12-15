"""FastAPI web server and REST API for local Tapo control."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, cast

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from .models import DeviceInventory, DiscoveredDevice, IrSendRequest, PlugStatus
from .service import DeviceNotFoundError, TapoConfigError, TapoService

_STATIC_DIR = Path(__file__).resolve().parent / "static"


def get_service(request: Request) -> TapoService:
    """Retrieve the shared `TapoService` from application state."""
    return cast(TapoService, request.app.state.service)


ServiceDep = Annotated[TapoService, Depends(get_service)]


def create_app(service: TapoService | None = None) -> FastAPI:
    """Create the FastAPI application with an optional injected `TapoService`."""
    app = FastAPI(title="Tapo Control", version="0.1.0")
    app.state.service = service or TapoService()

    @app.exception_handler(TapoConfigError)
    async def handle_config_error(
        _request: Request, exc: TapoConfigError
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(DeviceNotFoundError)
    async def handle_not_found(
        _request: Request, exc: DeviceNotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/devices", response_model=DeviceInventory)
    async def list_devices(svc: ServiceDep) -> DeviceInventory:
        return await svc.get_inventory()

    @app.post("/api/discover", response_model=list[DiscoveredDevice])
    async def discover_devices(
        svc: ServiceDep,
        target: str | None = None,
        timeout_s: int | None = None,
    ) -> list[DiscoveredDevice]:
        return await svc.discover(target=target, timeout_s=timeout_s)

    @app.post("/api/plugs/{identifier}/on", response_model=PlugStatus)
    async def plug_on(identifier: str, svc: ServiceDep) -> PlugStatus:
        return await svc.set_plug_power(identifier, on=True)

    @app.post("/api/plugs/{identifier}/off", response_model=PlugStatus)
    async def plug_off(identifier: str, svc: ServiceDep) -> PlugStatus:
        return await svc.set_plug_power(identifier, on=False)

    @app.post("/api/plugs/{identifier}/toggle", response_model=PlugStatus)
    async def plug_toggle(identifier: str, svc: ServiceDep) -> PlugStatus:
        return await svc.toggle_plug(identifier)

    @app.post("/api/ir/{remote_identifier}/send")
    async def send_ir(
        remote_identifier: str,
        payload: IrSendRequest,
        svc: ServiceDep,
    ) -> dict[str, str]:
        try:
            await svc.send_ir_key(remote_identifier, payload.key_name)
        except DeviceNotFoundError:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "sent", "remote": remote_identifier, "key": payload.key_name}

    return app
