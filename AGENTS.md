# AGENTS — vertex_orchestrator

This file provides compact, high-signal guidance for future coding-agent sessions working in this repo.

## Commands

| Action | Command |
|--------|---------|
| Run all tests | `python -m pytest -q` |
| Run one test file | `python -m pytest tests/test_a2a_router.py -q` |
| Start the REST API server | `PYTHONPATH=src python -m vertex_orchestrator.server` |
| Start server with API key (recommended) | `ORCHESTRATOR_API_KEY="<key>" PYTHONPATH=src python -m vertex_orchestrator.server` |
| Start via PowerShell (from repo root) | `$env:ORCHESTRATOR_API_KEY="***"; .venv\Scripts\python.exe -m vertex_orchestrator.server` |
| Start the MCP server | `PYTHONPATH=src python -m vertex_orchestrator.mcp_server` |
| Docker build (optional) | `docker build -t vertex-orchestrator .` |

The venv at `.venv` needs at least `pytest`, `pydantic`, `google-api-core`,
and `google-genai` (all declared in `pyproject.toml`; dev extras add `pytest`).

## Project structure

- **Source**: `src/vertex_orchestrator/` — 16 Python modules:
  - Core engine: `orchestrator.py`, `config.py`, `paths.py`
  - Runners: `crewai_runner.py`, `autogen_runner.py`, `aider_runner.py`, `ollama_runner.py`, `cline_runner.py`
  - Services: `server.py` (stdlib HTTP, ~55 routes), `mcp_server.py`, `a2a_router.py`, `event_log.py`
  - Managers: `agents_cli_manager.py`, `culina_manager.py`, `overseer_manager.py`
  - Recovery: `recovery.py` (see RECOVERY-SPLIT-PLAN.md)
  - UI: `static/index.html`
- **Tests**: `tests/` — 18 test files (191 passing, 1 module skipped);
  `tests/test_sse_stream.py` is skipped because the `agent_bus` module is a
  phantom — see PHANTOM-MODULES.md
- **Config**: `pyproject.toml` sets `pythonpath = ["src"]` and `testpaths = ["tests"]`
- **Key entrypoint**: `Orchestrator` class in `orchestrator.py` routes
  `TaskType.ANALYSIS → CrewAI`, `TaskType.CONVERSATION → AutoGen`,
  `TaskType.EDIT → Aider`, with an Ollama fallback and OpenRouter tier

## Environment

| Variable | Required? | Default | Meaning |
|----------|-----------|---------|---------|
| `GOOGLE_CLOUD_PROJECT` | Yes (for server) | `not-set` | GCP project ID for Vertex AI |
| `VERTEXAI_LOCATION` | No | `us-central1` | Vertex AI region |
| `ORCHESTRATOR_API_KEY` | No | *empty* | If set, auth required on POST endpoints (`Authorization: Bearer <key>`) |
| `OPENROUTER_API_KEY` | No | *empty* | Enables the OpenRouter tier (`config.py` reads it) |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | No | *empty* | Enables the `/ai/generate` Gemini Live path in `server.py` |
| `ORCHESTRATOR_FALLBACK` | No | `true` | Enables automatic Ollama fallback when Vertex AI fails |
| `ORCHESTRATOR_HOST` / `ORCHESTRATOR_PORT` | No | `0.0.0.0` / `8000` | Server bind address (Dockerfile sets both) |
| `ORCHESTRATOR_ALLOWED_BASE` | No | first existing dev base | Base dir for EDIT `file_path` restriction |
| `ORCHESTRATOR_DEVELOPMENT_BASE` | No | see `paths.py` | Replaces the default roots searched for sibling repos |
| `ORCHESTRATOR_RECOVERY_REPO` | No | first existing candidate | Explicit recovery repository path |

See `.env.example` for a starting template (placeholders only — no real secrets).

## Task routing

- `TaskType.ANALYSIS` → CrewAI (structured analysis, auditing) — `orchestrator.py:104`
- `TaskType.CONVERSATION` → AutoGen (multi-agent dialogue) — `orchestrator.py:105`
- `TaskType.EDIT` → Aider (direct file editing) — `orchestrator.py:106`
- Fallback chain: Vertex AI → local Ollama (`OllamaConfig`, default models
  `gemma4:31b` analysis / `gemma4:26b` conversation+edit) → OpenRouter tier

## Path resolution

`src/vertex_orchestrator/paths.py` is the source of truth for every
filesystem boundary. Do not hardcode machine-specific locations.

| Function | Purpose |
|----------|---------|
| `paths.user_home()` | Home dir; blank env vars treated as unset, falls back to `HOMEDRIVE`/`HOMEPATH` |
| `paths.normalize(p)` | Absolute, symlink-free, `..`-collapsed; strips Windows `\\?\` prefix |
| `paths.is_within(base, target)` | Safe containment check for EDIT confinement |
| `paths.allowed_base()` | Root that EDIT `file_path` values are confined to |
| `paths.recovery_repo()` | Recovery repository to operate on |
| `paths.development_bases()` | Ordered roots searched for sibling repositories |

**Known follow-up**: `server.py`'s `/execute` route (the `"file_path" in
body` branch) still resolves the confinement base inline with
`os.path.normpath(os.path.abspath(...))` instead of calling
`paths.allowed_base()` / `paths.is_within()`. New code must use
`paths.py`; migrating that route is an open TODO.

## Phantom modules

`compute_waterfall`, `dcc_governance`, `autonomous_loops`, and `agent_bus`
are imported from `server.py` / `orchestrator.py` but do **not** exist in
this checkout (they live on another machine). All call sites are wrapped in
try/except so the server starts and the affected routes return an error
payload instead of crashing. See PHANTOM-MODULES.md.

## Auth

- `GET /health` and `GET /providers`: no auth check
- All other POST endpoints: require `Authorization: Bearer <key>` if `ORCHESTRATOR_API_KEY` is set
- If `ORCHESTRATOR_API_KEY` is not set, endpoints run open (local dev only)
- Server startup prints auth status: `"ENABLED (ORCHESTRATOR_API_KEY set)"` or `"OPEN (no key set — local dev only)"`

## Recovery module

- `src/vertex_orchestrator/recovery.py` — `RecoveryIntegration` class
- Sanitizes all sensitive data (seeds, WIF keys, passphrases) before anything reaches the AI
- Recovery endpoints: `/recovery/targets`, `/recovery/status`, `/recovery/analyze-seeds`, `/recovery/passphrases`, `/recovery/analyze-log`
- The recovery repo path should come from `paths.recovery_repo()`; some
  routes in `server.py` still hand-build the path from `USERPROFILE` +
  hardcoded `OneDrive/ConsolidatedDevelopment` segments — that is exactly
  the duplication `paths.py` exists to remove and is slated for the split
  in RECOVERY-SPLIT-PLAN.md
- MCP tools mirroring these live in `mcp_server.py` (`recovery_status`,
  `recovery_targets`, `recovery_analyze_seeds`, `recovery_passphrases`, `recovery_analyze_log`)

## Testing quirks

- 18 test files; tests use `backend=lambda` doubles — real runner execution
  requires installed libraries (crewai, pyautogen, aider-chat, google-genai)
  and credentials, which CI does not have
- `tests/test_sse_stream.py` self-skips when `agent_bus` is absent
- `tests/test_a2a_router.py::TestAgentsCliManager::test_version` mocks
  `_run_cli` — the real `agents-cli` binary is not installed everywhere
- Heavy optional deps (crewai, pyautogen, aider-chat) are **not** installed
  for the default test run; they are only needed to exercise real runners

## Server route map (selected)

- Health/config: `/health`, `/providers`, `/fallback/status`, `/overseer/status`, `/culina/status`
- Execution: `/execute`, `/batch`, `/cline/execute`, `/ai/generate`
- A2A: `/a2a/route`, `/a2a/send`, `/a2a/broadcast`, `/a2a/agents`, `/a2a/messages`, `/a2a/tree`, …
- Waterfall/DCC: `/waterfall/*`, `/dcc/*` (phantom-backed — see PHANTOM-MODULES.md)
- Loops: `/loops/*` (phantom `autonomous_loops`)
- Agents CLI: `/agents-cli/*` (wraps google-agents-cli)
- Overseer: `/overseer/start|stop|mcp|proxy/*` (spawns the Node service under `recovery_overseer/`)
- Webhooks: `/webhooks`, `/webhooks/register`, `/webhooks/unregister`
- Telemetry: `/telemetry/stream` (SSE)

`mcp_server.py` proxies the same engine over the MCP tool protocol.
