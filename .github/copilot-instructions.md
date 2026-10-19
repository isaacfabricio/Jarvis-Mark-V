# Repository guidance

## Architecture

- The root `cerebro_api.py` is the Python FastAPI “Cérebro Central.” It integrates Gemini, encrypted memory, and optional weather data; it serves the legacy static UI in `frontend/`. It requires `GEMINI_API_KEY`, `VAULT_KEY`, and `JARVIS_TOKEN`; weather integration uses `WEATHER_API_KEY` or `OPENWEATHER_API_KEY`.
- `hud/` and `jarvis_hologram_ui/` are separate Node/React HUD workspaces with parallel client, server, shared, and test layouts. Their Node server (`server/_core/index.ts`) uses Express/tRPC and Vite in development; it is separate from the Python WebSocket service. Check which workspace is being changed, and keep matching behavior aligned in both when appropriate.
- In each HUD workspace, `shared/jarvisProtocol.ts`, `shared/jarvisRuntime.ts`, and `shared/jarvisHudFlow.ts` hold reusable protocol parsing, browser runtime helpers, and state/effect transitions. `client/src/pages/Home.tsx` connects those helpers to the HUD.
- The Python service and HUD communicate at `/ws`. Authenticate with the first JSON frame (`{"tipo":"auth","token":"...","cliente":"hud"}` or `cliente:"agente"`); never put the token in the URL. Keep the JSON contract aligned: commands and telemetry use Portuguese keys such as `tipo`, `comando`, `cpu`, and `ram`; server events use `type`, `log`, `status`, and `acao`. Agent telemetry is routed to authenticated HUD clients; command responses stay on the initiating WebSocket. Weather is fetched separately from `/api/clima/{cidade}`.
- `agente_windows.py` is an optional Windows voice/telemetry client for the same WebSocket service. Install its pinned extras with `python -m pip install -r requirements-agent.txt`. The root `iniciar_jarvis.bat` starts the Python service, not either Node HUD.
- `.github/mcp.json` configures the Playwright MCP server for browser-based HUD exploration and checks. Copilot CLI loads this repository-level configuration after the workspace is trusted; the server runs via `npx` when needed.

## Build, test, and quality commands

Run Node commands from the HUD workspace being changed (`hud/` or `jarvis_hologram_ui/`), not from the repository root:

```powershell
pnpm install
pnpm test
pnpm exec vitest run server/jarvisProtocol.test.ts
pnpm check
pnpm build
```

The single-test command can target any test file under `server/`, for example `server/jarvisHudFlow.test.ts` or `server/jarvisRuntime.test.ts`. Vitest includes `server/**/*.test.ts` and `server/**/*.spec.ts`. `pnpm check` runs TypeScript without emitting files. `pnpm format` runs Prettier over the workspace; to format only changed files, use `pnpm exec prettier --write <paths>`. There is no configured lint script.

The `dev` script sets `NODE_ENV` with POSIX shell syntax. In Windows PowerShell, start the development server with:

```powershell
$env:NODE_ENV = "development"; pnpm exec tsx watch server/_core/index.ts
```

From the repository root, install Python dependencies and run the central API with:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe cerebro_api.py
```

For the Windows voice/telemetry client, install `requirements-agent.txt` in the same virtual environment before running `agente_windows.py`. Local browser connections use `ws://127.0.0.1:8000/ws`; remote deployments must terminate TLS and use `wss://`.

The root `dockerfile` can be built with `docker build -t jarvis-mark-v .`. No root-level Python test or lint command is configured.

## Code and test conventions

- Keep protocol and HUD flow logic in the workspace's `shared/` modules rather than embedding it in React components. Cover changes to parsing, state transitions, or reconnection helpers with the corresponding Vitest tests in `server/`.
- Treat the WebSocket message shapes and status names (`STANDBY`, `THINKING`, `SPEAKING`) as a cross-language API: update both Python and TypeScript sides together when changing the contract.
- The two HUD directories are distinct workspaces with their own `package.json` and lockfile. Install, test, build, and format within the workspace being worked on; do not assume a command run at the repository root applies to either one.
