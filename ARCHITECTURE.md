# vertex_orchestrator — Architecture

## What it is

A Python backend exposing three agent frameworks over one REST API.
Recovery-operation code was carved out into a separate private codebase
before publication.

| Task | Routed to | What it does |
|------|-----------|-------------|
| ANALYSIS | CrewAI | Structured analysis and auditing |
| CONVERSATION | AutoGen | Multi-agent dialogue (via litellm) |
| EDIT | Aider | Direct file editing on a target path (restricted to ConsolidatedDevelopment) |

All three talk to Google Vertex AI (gemini-2.5-pro / gemini-2.5-flash in us-central1), via `GOOGLE_CLOUD_PROJECT` env var and ADC credentials.

## HTTP server

- Binds to `0.0.0.0:8000` — all interfaces
- **Auth**: API key via `ORCHESTRATOR_API_KEY` env var. If set, POST endpoints require `Authorization: Bearer <key>`. If not set, runs open (local dev only).
- **File access**: `EDIT` task `file_path` restricted to `ConsolidatedDevelopment/` directory. Paths outside get 403.
- CORS: `Access-Control-Allow-Origin: *` (for Android app bridge)
- **Event logging**: Auth failures and key operations logged to `~/docs/events/` via `event_log.py`

### Endpoints

| Endpoint | Method | Auth | Purpose |
|----------|--------|------|---------|
| /health | GET | No | Health check, lists providers + project + fallback status |
| /fallback/status | GET | No | Ollama fallback configuration & model availability |
| /providers | GET | No | List available agent frameworks + models |
| /execute | POST | Yes | Execute single task (ANALYSIS/CONVERSATION/EDIT) |
| /batch | POST | Yes | Execute multiple tasks in sequence |
| /cline/execute | POST | Yes | Execute a task via Cline CLI (local autonomous coding with Ollama) |
| /webhooks | GET | Yes | List registered webhook callbacks |
| /webhooks/register | POST | Yes | Register a callback URL for event notifications |
| /webhooks/unregister | POST | Yes | Remove a registered callback URL |

### MCP Server

The `mcp_server.py` module exposes orchestrator endpoints as MCP tools
over JSON-RPC 2.0 / stdio. MCP-compatible clients (Claude, Cline, Hermes)
can call task execution and service management through the standard
Model Context Protocol.

```json
{
  "mcpServers": {
    "vertex-orchestrator": {
      "command": "python",
      "args": ["-m", "vertex_orchestrator.mcp_server"]
    }
  }
}
```

**Tools**: execute_task, batch_execute, fallback_status, health, webhook_*,
a2a_*, agents_cli_*

**3 MCP resources**: orchestrator://health, orchestrator://providers, orchestrator://fallback

## Security posture

| Risk | Status |
|------|--------|
| No auth on endpoints | **Fixed** — ORCHESTRATOR_API_KEY required |
| Arbitrary file_path on EDIT | **Fixed** — restricted to ConsolidatedDevelopment |
| CORS wide-open | Intentional — Android app needs cross-origin |

## Running the server

```powershell
cd <repo-root>          # wherever this repository is checked out
$env:ORCHESTRATOR_API_KEY="***"
.venv\Scripts\python.exe -m vertex_orchestrator.server
```

## Testing

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
# 189 passed, 1 skipped
```

All three providers confirmed live with Vertex AI:
- CrewAI: returns structured analysis
- AutoGen: returns conversation responses via litellm
- Aider: edits files locally through Vertex AI

### A2A brain requests

`POST /a2a/inbox` connects external orchestrators to the local Vertex brain.
`agent_brain.py` supplies the framework-neutral brain contract, correlated
response adapter, and peer-send context. `vertex_brain.py` routes requests to
the existing CrewAI, AutoGen, and Aider execution paths. The inbox is
synchronous and uses API-key authentication. See `docs/A2A-BRAIN.md` for the
message schema and peer registration.
