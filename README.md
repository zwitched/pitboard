# Pitboard

Local telemetry board for Star Citizen, built for LighterBurrito. It talks only to the game's own gRPC server on this PC (`127.0.0.1:2942`) and shows a dashboard you control. No memory reading, no launcher mods, no account calls.

Pitboard 5.0.0 uses CIG's official Star Citizen Alpha 5.0.0 Telemetry SDK schema (`sc.game.telemetry.v1`, SDK crates 0.2.0) from [cig-oss/starcitizen-sdk](https://github.com/cig-oss/starcitizen-sdk). The bundled `.proto` files and compiled descriptor live in `schema/official/`. Practice mode still uses the synthetic schema in `schema/synthetic/`.

Unofficial. Not affiliated with Cloud Imperium Games. The SDK files are covered by the Star Citizen Developer Terms and Licence in `schema/official/licenses/STAR-CITIZEN-SDK-LICENSE.txt`. This is a free, non-commercial community tool.

## What you get

- Character vitals, wallet, location, seat, CrimeStat, and tracked contract from the 5.0.0 `actor` frame.
- Ship instruments, hull, G-meter, boost, 4-face shields, power groups, doors, weapons, countermeasures, all 10 cockpit annunciators, and quantum travel.
- Command buttons from `ListTriggerableActions` / `TriggerGameAction`, including holdable actions, the 10-second hold cap, and the 200 ms per-action rate limit. Rejected, filtered, and rate-limited results use the official status enum.
- Hazardous commands (self-destruct, eject, main power off, opening or unlocking doors, ports, and cargo) stay off until you arm them on this PC, and each one still needs a hold to confirm.
- LAN access off by default. Turning it on is unencrypted and uses a random token.
- An MFD tab styled like a ship multi-function display.
- A practice gRPC server for tests and for using the board without the game.
- A session log you can turn on later, and a small extension seam for something like a Stream Deck.

## Setup (PowerShell)

From the repo folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -r requirements.txt
```

If `py` is not on your PATH, use `python` instead. You need Python 3.11 or newer. The requirements include `websockets`. Uvicorn does not install that on its own, and without it the page loads but the live stream never connects.

Run the tests (dev dependencies):

```powershell
pip install -r requirements-dev.txt
pytest
```

## Enable telemetry in the game

Star Citizen 5.0.0 hosts `GameTelemetryService` on `127.0.0.1:2942`. The service is off until you turn it on. Every call must send:

```text
authorization: Bearer <passphrase>
```

`Bearer ` is case-sensitive. The connection is not encrypted.

1. In the game, open **Options > Comms, FOIP, VR & Head Tracking**.
2. Set **Game Telemetry** to **Yes**.
3. Set **Game Telemetry Actions** to **Yes** if you want Pitboard to send commands.
4. Click **Game Telemetry Passphrase** and copy it.
5. Paste it into Pitboard Settings, or start with `--passphrase`, or set `PITBOARD_PASSPHRASE`.

If you click **Regenerate**, the game closes the stream. Paste the new passphrase into Pitboard.

You can also put this in `user.cfg`:

```ini
server.game.telemetry.enabled=1
server.game.telemetry.trigger.actions.enabled=1
```

The stream starts after your character has spawned. A missing or wrong passphrase returns `UNAUTHENTICATED`. A burst of wrong passphrases returns `RESOURCE_EXHAUSTED` for up to a second. If the game has no passphrase yet, or the port is closed, the call returns `UNAVAILABLE`.

## Schema

Live mode loads the bundled 5.0.0 descriptor by default. Override it with `--schema` or `PITBOARD_SCHEMA`. Practice mode (`--mock`) uses the synthetic schema and does not need a passphrase.

The old extractor is still in `tools/extract_proto.py` if you need a descriptor from a local `StarCitizen.exe`. That is no longer required for 5.0.0.

If a field shows up under Unmapped on the ship tab, map it without editing code. Create `data\field_map.json`:

```json
{
  "character.health": "actor.vitals.health.current",
  "ship.speed": "vehicle.state.flight.instruments.speed"
}
```

## Run

Game running, passphrase saved:

```powershell
python -m pitboard
```

Open http://127.0.0.1:9477/ on this PC. The dashboard access token is written to `data\settings.json` and is not printed. The Game Telemetry Passphrase is stored in the same file (mode 600 on Unix) and is never shown in the snapshot.

Practice range, no game:

```powershell
python -m pitboard --mock
```

The banner says the numbers are simulated. `--mock` does not connect to port 2942.

Useful flags:

```powershell
python -m pitboard --port 9477 --open
python -m pitboard --passphrase "paste-from-the-game"
python -m pitboard --record
python -m pitboard --local
python tools\mock_telemetry_server.py --port 29421
```

`--record` appends a JSONL session under `data\sessions\`. Neither the dashboard token nor the game passphrase is written there.

Settings live in `data\settings.json`. Override the folder with `PITBOARD_HOME`. Override the descriptor path with `PITBOARD_SCHEMA`.

## Update an existing Windows install

If Pitboard already lives at `C:\Users\nickp\pitboard`:

```powershell
cd C:\Users\nickp\pitboard
git pull
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Then start it again with `python -m pitboard`. Open Settings, paste the in-game Game Telemetry Passphrase, and save. After a game regenerate, paste the new value the same way.

## Safety

- The dashboard binds to `127.0.0.1` unless LAN is on. The game target must be loopback too. Pitboard will not dial a remote telemetry port.
- Browser calls must come from the same host that served the page. The token is compared in constant time and redacted from logs.
- Hazardous commands are refused unless Settings on this PC has them armed, the request is from this PC (not a phone), and the UI has held the button long enough to mint a one-time confirmation.
- LAN access is off by default. The page warns that the link is not encrypted.
- The game port requires the telemetry passphrase. Keeping Pitboard on loopback still matters, because the game connection itself is not encrypted.

## Phone or tablet

On this PC, open Settings, turn on LAN access, restart Pitboard, and use the link or QR code shown there. The phone must be on the same network. The connection is plain HTTP.

## Windows executable (optional)

On Windows, with the venv active and PyInstaller installed (`pip install pyinstaller`):

```powershell
.\tools\build_windows.ps1
```

That produces `dist\pitboard.exe`. It is not signed, so SmartScreen may warn the first time. Settings and logs are written to a `data` folder next to the exe.

## Layout

| Path | Role |
| --- | --- |
| `pitboard/` | App: schema loader, gRPC link, passphrase, normalizer, safety, HTTP, WebSocket |
| `web/` | Dashboard (character, ship, actions, MFD) |
| `schema/official/` | Official 5.0.0 `api.proto`, `types.proto`, and compiled descriptor |
| `schema/synthetic/` | Original practice schema, not from the game |
| `schema/extracted/` | Optional local descriptors. Gitignored |
| `tools/extract_proto.py` | Optional scan of `StarCitizen.exe` |
| `tools/mock_telemetry_server.py` | Practice server on loopback |

## What was tested without the game

The practice server, dashboard API, passphrase metadata, auth error mapping, `TriggerGameAction` status codes, Availability `.active` / inverted `ifcs_coupled`, a full official 5.0.0 frame, hazardous-command gates, and host checks are covered by `pytest`.

Not verified here, because this environment has no Star Citizen install: a live 5.0.0 stream from the game client.
