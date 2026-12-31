# vertex_orchestrator — Architecture

## Overview

`vertex_orchestrator` is a cross-provider agent orchestration backend that exposes multiple agent runtimes, provider paths, and agent-to-agent (A2A) control surfaces behind one HTTP/MCP interface. It is designed to run locally or as a service, route work to the right execution backend, and support autonomous workflows through A2A delegation, webhooks, telemetry, and pluggable brain adapters.

This repository contains the orchestration/control plane. Some optional autonomy subsystems referenced by the server/orchestrator are **phantom modules** in this checkout (not present locally) and are handled gracefully; see [PHANTOM-MODULES.md](PHANTOM-MODULES.md).

## Design goals

- **All-inclusive routing**: one API for analysis, conversation, file-editing, and direct provider calls.
- **Cross-provider execution**: Vertex AI (primary), local Ollama (fallback/local), OpenRouter (direct provider path), and Cline CLI (local agentic coding).
- **Autonomy-ready control plane**: A2A inbox/routing, hierarchical delegation/escalation, webhooks, telemetry SSE, and MCP tool access for external agents/clients.
- **Safe boundaries**: centralized path resolution/confinement (`paths.py`) and API-key auth for mutating/execution endpoints.
- **Graceful degradation**: optional/phantom integrations fail with explicit errors/notes instead of crashing the server.

## Core components

| Area | Modules | Responsibility |
|------|---------|----------------|
| Orchestration core | `orchestrator.py`, `config.py`, `paths.py` | Task routing, provider config, fallback decisions, filesystem boundaries |
| Agent runners | `crewai_runner.py`, `autogen_runner.py`, `aider_runner.py`, `ollama_runner.py`, `cline_runner.py` | Execute tasks via CrewAI, AutoGen, Aider, local Ollama, or Cline CLI |
| HTTP API | `server.py`, `static/index.html` | stdlib `ThreadingHTTPServer` REST API + static UI |
| MCP surface | `mcp_server.py` | JSON-RPC 2.0 / stdio MCP tools and resources proxying orchestrator capabilities |
| A2A routing/brains | `a2a_router.py`, `agent_brain.py`, `vertex_brain.py` | Agent registry/routing, hierarchy, brain contract, Vertex-backed A2A inbox execution |
| Ops/observability | `event_log.py`, `agents_cli_manager.py` | Structured local event logging, Google Agents CLI integration |
| Optional/phantom integrations | `compute_waterfall`, `dcc_governance`, `autonomous_loops`, `agent_bus` (not in checkout) | Waterfall routing, DCC governance, autonomous loops, agent-bus SSE tests |

## Task routing and provider model

### Primary task types (`/execute`, orchestrator)

| TaskType | Runner | Use |
|----------|--------|-----|
| `ANALYSIS` | CrewAI | Structured analysis/auditing |
| `CONVERSATION` | AutoGen | Multi-agent dialogue/conversational tasks |
| `EDIT` | Aider | File editing (confined to allowed base) |

`/batch` executes multiple tasks sequentially through the same orchestrator.

### Fallback and provider paths

- **Vertex AI primary**: `VertexAIConfig` (project/location/model) drives CrewAI/AutoGen/Aider model selection.
- **Automatic Ollama fallback**: when `fallback_enabled` is true and a retryable Vertex AI error occurs, `Orchestrator.execute()` retries via `OllamaRunner` using `OllamaConfig` (env-responsive model mapping / host / think mode).
- **Direct provider endpoint (`/ai/generate`)**: supports `openrouter` (default when `OPENROUTER_API_KEY` is set), `ollama/local`, and `vertex_ai/google/gemini` provider modes.
- **Cline endpoint (`/cline/execute`)**: runs local Cline CLI (`ClineRunner`) for agentic coding with configured provider/model (default Ollama model mapping).
- **OpenRouter config**: `OpenRouterConfig` exists for OpenRouter-compatible model routing/attribution; waterfall Tier 2 is part of the phantom `compute_waterfall` design.
- **Waterfall execution (`execute_with_waterfall`, `/waterfall/*`)**: optional 3-tier routing concept (local/Ollama, OpenRouter, Vertex) behind the phantom `compute_waterfall` module; unavailable in this checkout returns explicit 503/failure.

## A2A and autonomy model

### A2A router (`a2a_router.py`)

The in-process A2A router provides:
- Agent registry (hub/fleet/service/external agent types, capabilities, keywords, endpoints)
- Keyword-based routing and direct send/broadcast
- Hierarchical agent model (`parent_id`, `level`) with tree inspection
- Delegation/report/escalation primitives (`/a2a/delegate`, `/a2a/report`, `/a2a/escalate`)
- Broadcast up/down the hierarchy
- Recent message log / traceability

### Brain interface (`agent_brain.py`, `vertex_brain.py`)

- `AgentBrain` is a runtime protocol: `handle(message, context) -> BrainResult`.
- `BrainAdapter` binds a brain to an agent identity and normalizes A2A request/response envelopes.
- `VertexBrain` executes inbound A2A requests through the existing `Orchestrator` (`analysis|conversation|edit`), preserving runner/fallback metadata.
- `/a2a/inbox` is the synchronous HTTP entrypoint for external orchestrators/agents to call the local brain.
- Peer delivery can use `ORCHESTRATOR_A2A_API_KEY`; explicit `/a2a/inbox` endpoints enable A2A response-envelope normalization.

### Autonomy/event surfaces

- **Webhooks** (`/webhooks/*`): register/unregister/list callback URLs; server emits events for task completion, A2A actions, agent-cli actions, telemetry, loop triggers, etc.
- **Telemetry** (`/telemetry`, `/telemetry/recent`, `/telemetry/stream`): in-memory event history plus SSE stream with subscription filters; events are also broadcast internally.
- **Autonomous loops** (`/loops/*`): control/status endpoints for autonomous loops. In this checkout the backing `autonomous_loops` module is phantom; routes degrade to static/status notes where applicable.
- **MCP**: exposes orchestrator operations as MCP tools/resources so external MCP clients can drive execution and inspection.

## HTTP API (selected route map)

Server: `python -m vertex_orchestrator.server` (default `0.0.0.0:8000`, configurable via `ORCHESTRATOR_HOST`/`ORCHESTRATOR_PORT`).

| Group | Endpoints | Notes |
|-------|-----------|-------|
| Health/config | `GET /`, `GET /health`, `GET /providers`, `GET /fallback/status` | `/health` and `/providers` do not require auth |
| Task execution | `POST /execute`, `POST /batch`, `POST /cline/execute`, `POST /ai/generate` | Provider/task execution paths; `/execute` EDIT paths confined |
| A2A routing/brain | `GET /a2a/agents`, `GET /a2a/messages`, `GET /a2a/tree`, `POST /a2a/route`, `POST /a2a/send`, `POST /a2a/inbox`, `POST /a2a/broadcast`, `POST /a2a/register`, `POST /a2a/unregister`, `POST /a2a/delegate`, `POST /a2a/report`, `POST /a2a/escalate`, `POST /a2a/broadcast-down`, `POST /a2a/broadcast-up` | A2A registry, routing, hierarchy, and brain inbox |
| Waterfall (phantom-backed) | `GET /waterfall/status`, `GET /waterfall/metrics`, `POST /waterfall/route`, `POST /waterfall/execute` | Returns 503 when `compute_waterfall` is absent |
| DCC governance (phantom-backed) | `GET /dcc/pending`, `POST /dcc/validate`, `POST /dcc/approve`, `POST /dcc/reject` | Returns 503 when `dcc_governance` is absent |
| Autonomous loops (phantom-backed) | `GET /loops/*`, `POST /loops/trigger*`, `POST /loops/start*`, `POST /loops/stop*` | Graceful degraded behavior when `autonomous_loops` is absent |
| Agents CLI | `GET /agents-cli/version`, `GET /agents-cli/playground`, `POST /agents-cli/create`, `POST /agents-cli/deploy`, `POST /agents-cli/eval`, `POST /agents-cli/run`, `POST /agents-cli/publish`, `POST /agents-cli/playground/start`, `POST /agents-cli/playground/stop` | Wraps `google-agents-cli` via `AgentsCliManager` |
| Webhooks | `GET /webhooks`, `POST /webhooks/register`, `POST /webhooks/unregister` | In-process webhook registry + event fanout |
| Telemetry | `GET /telemetry/recent` (and aliases), `GET /telemetry/stream` (SSE), `POST /telemetry` | In-memory telemetry history/stream |

## MCP server

`mcp_server.py` exposes orchestrator functionality as MCP tools/resources over JSON-RPC 2.0 stdio.

- **Run**: `python -m vertex_orchestrator.mcp_server`
- **Typical tools**: `execute_task`, `batch_execute`, `fallback_status`, `health`, webhook tools, A2A tools, agents-cli tools
- **Resources**: `orchestrator://health`, `orchestrator://providers`, `orchestrator://fallback`
- Intended for MCP-compatible clients (e.g., Claude/Cline/Hermes-style integrations).

## Security and filesystem boundaries

- **API auth**: if `ORCHESTRATOR_API_KEY` is set, protected POST endpoints require `Authorization: Bearer <key>` (or equivalent accepted header handling in server). If unset, server runs open for local development.
- **A2A peer auth**: outbound peer inbox calls can use `ORCHESTRATOR_A2A_API_KEY`; inbound A2A inbox follows server auth policy.
- **EDIT confinement**: `/execute` enforces `file_path` to be within `paths.allowed_base()` (`paths.is_within()`), preventing path escape.
- **Path normalization**: `paths.py` normalizes/resolves paths (including Windows `\\?\` handling) and is the source of truth for filesystem boundaries.
- **CORS**: permissive (`*`) for local/app bridge use.
- **Event logging**: security/operational events are written as JSONL via `event_log.py`.

## Configuration (key env vars)

See `.env.example` for a template.

| Variable | Purpose |
|----------|---------|
| `GOOGLE_CLOUD_PROJECT`, `VERTEXAI_LOCATION` | Vertex AI project/region |
| `ORCHESTRATOR_API_KEY` | Protects HTTP POST endpoints when set |
| `ORCHESTRATOR_A2A_API_KEY` | Bearer token for outbound peer `/a2a/inbox` calls |
| `ORCHESTRATOR_FALLBACK` | Enables Vertex->Ollama fallback |
| `ORCHESTRATOR_HOST`, `ORCHESTRATOR_PORT` | Server bind address/port |
| `OLLAMA_HOST`, `OLLAMA_MODEL_*`, `OLLAMA_THINK` | Local Ollama fallback/runtime settings |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Gemini/AI Studio path for `/ai/generate` |
| `OPENROUTER_API_KEY` | Enables OpenRouter provider path/config |
| `ORCHESTRATOR_ALLOWED_BASE`, `ORCHESTRATOR_DEVELOPMENT_BASE`, `ORCHESTRATOR_RECOVERY_REPO` | Path confinement and repo discovery |
| `ORCHESTRATOR_TELEMETRY_LOG` | Telemetry JSONL sink |

## Running and testing

```powershell
# From repo root (PowerShell)
$env:ORCHESTRATOR_API_KEY="***"
.venv\Scripts\python.exe -m vertex_orchestrator.server
```

```bash
# REST server
PYTHONPATH=src python -m vertex_orchestrator.server

# MCP server
PYTHONPATH=src python -m vertex_orchestrator.mcp_server

# Tests
python -m pytest -q
```

Current test baseline (per `AGENTS.md`): 212 passed, 1 skipped. `tests/test_sse_stream.py` is skipped when `agent_bus` (phantom module) is absent.

## Known limitations / follow-ups

- **Phantom modules**: `compute_waterfall`, `dcc_governance`, `autonomous_loops`, and `agent_bus` are not in this checkout; corresponding features are intentionally degraded/fail-safe.
- **In-memory state**: webhook registry, telemetry history, A2A message history, and duplicate-suppression state are process-local (not durable across restart).
- **Synchronous A2A inbox**: `/a2a/inbox` executes synchronously in-process (no durable queue/worker).
- **Provider behavior depends on credentials/runtime**: real Vertex/Gemini/OpenRouter/Ollama/Cline execution requires configured credentials/binaries/services.
- **Docs drift risk**: keep `ARCHITECTURE.md`, `AGENTS.md`, and route maps aligned when endpoints or routing change.
