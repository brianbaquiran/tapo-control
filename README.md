# tapo-control

[![CI](https://github.com/brianbaquiran/tapo-control/actions/workflows/ci.yml/badge.svg)](https://github.com/brianbaquiran/tapo-control/actions/workflows/ci.yml)
[![Coverage](https://raw.githubusercontent.com/brianbaquiran/tapo-control/badges/coverage.svg)](https://github.com/brianbaquiran/tapo-control/actions/workflows/ci.yml)

Local programmatic, CLI, and desktop web interface for TP-Link Tapo smart plugs, IR hubs (H110), paired IR remotes, and temperature/humidity sensors (T310/T315).

## Configuration

1. Copy `.env.example` to `.env`:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Set your **TP-Link ID** email and password (the same credentials you use in the Tapo mobile app; required for local KLAP/TPAP handshakes). If you normally sign in with Google/Apple SSO, set a TP-Link password in the Tapo app under `Me -> Account` (or via Forgot Password).

3. If devices reject local connections, enable **Third-Party Compatibility** in the Tapo app under `Me -> Third-Party Services`.

4. *(Optional, recommended)* Run `uv run tapo-control discover` and add your devices' static/reserved LAN IPs to `.env` so requests connect directly via unicast instead of waiting for UDP broadcast discovery.

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `TAPO_USERNAME` | Yes | `""` | TP-Link ID email |
| `TAPO_PASSWORD` | Yes | `""` | TP-Link ID password |
| `TAPO_PLUG_IPS` | No | `""` | Comma-separated smart plug IPs |
| `TAPO_HUB_IPS` | No | `""` | Comma-separated Tapo hub IPs |
| `TAPO_DISCOVERY_TARGET` | No | `255.255.255.255` | UDP broadcast address when IPs are omitted |
| `TAPO_DISCOVERY_TIMEOUT_S` | No | `5` | Discovery timeout in seconds |
| `TAPO_HOST` | No | `127.0.0.1` | Web server bind host |
| `TAPO_PORT` | No | `8000` | Web server bind port |

## Usage

### CLI

```powershell
uv run tapo-control discover
uv run tapo-control status
uv run tapo-control plug "Desk Plug" toggle
uv run tapo-control ir keys "Fujitsu AC"
uv run tapo-control ir send "Fujitsu AC" POWER_ON
```

### Web Interface

```powershell
uv run tapo-control serve
```

Then open `http://127.0.0.1:8000` in your browser.

## Development Setup

```powershell
uv sync
uv run pre-commit install
```

## Checks & Tests

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run python -m unittest discover -s tests -v
```

## License

Copyright (c) 2026 Brian Baquiran. All rights reserved.
