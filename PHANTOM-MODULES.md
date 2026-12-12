# Phantom modules

These modules are imported by the engine but are **not present in this
repository**. They live on the original authoring machine and were never
committed. This document lists every import site, how the current copy
behaves when the module is missing, and the decision needed before this
branch could be pushed public.

| Module | What it is (inferred from call sites) |
|--------|---------------------------------------|
| `compute_waterfall` | 3-tier dynamic compute waterfall: routes a `ComputeTask` across local Ollama / OpenRouter / Vertex AI tiers with SLA and cost budgets |
| `dcc_governance` | Delegation Context Chain (DCC) governance + Centaur escalation gate: validates and approves risky agent-to-agent delegations |
| `autonomous_loops` | Background autonomous loop manager (recovery scanning, code review, filesystem monitoring, deployment pipeline, research) |
| `agent_bus` | SSE broker for the `/agent_bus` message-stream feature: handshake, broadcast, subscription filters, keep-alive heartbeats |

## Import sites and current handling

### `compute_waterfall`

| Site | Handling when missing |
|------|-----------------------|
| `src/vertex_orchestrator/server.py:470` — GET `/waterfall/status` | try/ImportError → `OrchestratorHandler._phantom_module_response` → HTTP 503 with a clear payload and `PHANTOM-MODULES.md` hint |
| `src/vertex_orchestrator/server.py:480` — GET `/waterfall/metrics` | same (HTTP 503) |
| `src/vertex_orchestrator/server.py:1019` — POST `/waterfall/route` | same (HTTP 503) |
| `src/vertex_orchestrator/server.py:1050` — POST `/waterfall/execute` | same (HTTP 503) |
| `src/vertex_orchestrator/orchestrator.py:~389` — `Orchestrator.execute_with_waterfall` | try/ImportError → returns a failed `OrchestratorResult` (`runner_used="compute_waterfall"`) and logs a warning; no exception escapes |

### `dcc_governance`

| Site | Handling when missing |
|------|-----------------------|
| `src/vertex_orchestrator/server.py:489` — GET `/dcc/pending` | HTTP 503 via `_phantom_module_response` |
| `src/vertex_orchestrator/server.py:1076` — POST `/dcc/validate` | HTTP 503 |
| `src/vertex_orchestrator/server.py:1113` — POST `/dcc/approve` | HTTP 503 |
| `src/vertex_orchestrator/server.py:1138` — POST `/dcc/reject` | HTTP 503 |
| `src/vertex_orchestrator/orchestrator.py:369` — Centaur gate check inside `execute_with_waterfall` | pre-existing try/except logs a warning and continues without the gate (unchanged) |

### `autonomous_loops`

| Site | Handling when missing |
|------|-----------------------|
| `src/vertex_orchestrator/server.py:534` — GET `/loops/status[/...]` | ImportError is caught, **logged**, and the route serves its built-in static loop catalog (HTTP 200). This fallback is intentional and is covered by `tests/test_server_extensions.py::test_get_loops_status` |
| `src/vertex_orchestrator/server.py:1421` — POST `/loops/trigger...` | caught, logged, reported as `"status": "triggered_async"` with a note (HTTP 200) |
| `src/vertex_orchestrator/server.py:1449, 1465, 1480, 1495` — POST `/loops/start|stop/{loop}`, `/loops/start-all`, `/loops/stop-all` | caught, logged, HTTP 200 with `"note"` carrying the error |

The autonomous_loops routes deliberately keep their pre-existing
graceful-degradation behavior (documented by the tests); only a clear
warning log line was added, plus each error message now points here.

### `agent_bus`

Not imported by any engine code — only by `tests/test_sse_stream.py`,
which now **skips itself** at collection time when the module is absent
("agent_bus module not present in this checkout"). The test file also
covered `server.py`'s `/telemetry/stream` SSE endpoint; that part will not
run until either `agent_bus` is committed or the test file is split so the
orchestrator-side SSE tests run standalone.

## Feature status

This repository ships the four integrations **feature-flagged** (option
3, decided for publication): the server starts clean everywhere, affected
routes answer 503/200-with-note, and nothing depends on code that is not
in the repo.
