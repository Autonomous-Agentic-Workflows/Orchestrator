# Local fallback runtime (this laptop)

How to run the vertex_orchestrator engine fully offline: Google Cloud /
Vertex / OpenRouter are left unset, every tier-1 check lands on the local
Ollama instance at `http://127.0.0.1:11434`, and the Vertex-failure
"usage bypass" routes real workloads to the local fleet.

Branch: `fallback/wiring-offline` (off `unified/prep-public`).

## Env var wiring

`OllamaConfig` reads these at **construction time** (dataclass default
factories), so every builder path honors them: plain `OllamaConfig()`,
`OllamaConfig.from_vertex_config()` (which `Orchestrator._run_ollama_fallback`
uses), and the server's `/fallback/status`.

| Env var | Local value | Purpose |
|---|---|---|
| `OLLAMA_HOST` | `127.0.0.1:11434` | Ollama endpoint (scheme added by `api_base`) |
| `OLLAMA_MODEL_ANALYSIS` | `gemma4-agentic` | TaskType.ANALYSIS (→ litellm `ollama/<m>`) |
| `OLLAMA_MODEL_CONVERSATION` | `qwen35-fast` | TaskType.CONVERSATION |
| `OLLAMA_MODEL_EDIT` | `qwen35-fast` | TaskType.EDIT |
| `OLLAMA_THINK` | `false` | Ollama thinking mode for capable models (`true`/`1`/`yes`/`on`) |

Unset slots keep the documented defaults (`gemma4:31b` analysis,
`gemma4:26b` conversation+edit). Vertex / Google / OpenRouter vars are
intentionally **empty** in `.env.local` (git-ignored, never commit it) so
nothing cloud-side can answer first.

Local fleet on `127.0.0.1:11434` (2026-12-08): `gemma4-agentic:latest`
(gemma4:12b-derived, 11.9B Q4_K_M), `qwen35-fast:latest` (qwen3.5:4b,
Q4_K_M), `gemma4-dev:latest`, plus public tags (`qwen3.5:4b`, `gemma4:12b`,
`glm-5.3-flash:cloud`, `qwen3.8:27b`).

## Prereq

```powershell
C:\git\engine-prep\.venv\Scripts\python -m pip install litellm
```

`litellm` powers `OllamaRunner._default_backend` (`ollama/<model>` via
`api_base=<OLLAMA_HOST>`). It is *not* in `pyproject [dependencies]`
(deliberately optional; tests use backend doubles), so install it locally.

## Smoke test: direct runner (real completion)

```powershell
C:\git\engine-prep\.venv\Scripts\python -m pip install litellm
# one-shot harness that loads .env.local, builds OllamaConfig from env and runs:
C:\git\engine-prep\.venv\Scripts\python -c "<harness from scratch dir>"
```

Result (2026-12-08, cold VM load, `analysis` → `ollama/gemma4-agentic`):

```
mapping  = {'analysis': 'gemma4-agentic', 'conversation': 'qwen35-fast', 'edit': 'qwen35-fast'}
reachable = True | OLLAMA_THINK=False
[OLLAMA-RUNNER] cold latency = 51.4s   → success, "The capital of Australia is Canberra."
[LITELLM-DIRECT] warm latency = 3.2s   | served model = ollama/gemma4-agentic
[LITELLM-DIRECT] tokens: prompt 248, completion 70, total 318
```

Cold model load dominates (gemma4-agentic ≈ 8 GB); allow ≥120 s on the first
call of a session. Warm calls are ~3-5 s.

## Usage-bypass verification (Vertex fails fast → Ollama serves)

No cloud side was started: `GOOGLE_CLOUD_PROJECT` /
`GOOGLE_APPLICATION_CREDENTIALS` unset, no OpenRouter key.

1. Boundary fast-fail: `VertexAIConfig(project_id="", ...)` raises
   `ValueError("project_id is required")` — nothing cloud-side can be built.
2. `Orchestrator.execute(TaskType.ANALYSIS, task, backend=...)` where the
   Vertex leg raises the **real**
   `google.api_core.exceptions.PermissionDenied` (no project/creds):
   detected as retryable, `_run_ollama_fallback` built the env-driven
   config, and `OllamaRunner` served the task.

```
[B] execute() bypass latency = 14.1s (includes gemma4-agentic warm load)
[B] OrchestratorResult(success=True, runner='crewai' [fallback],
    output='The boiling point of water is 100 degrees Celsius ...')
    fallback_used=True, fallback_error=<no project/creds message>
```

3. `execute_with_waterfall()`: the routing itself lives in the phantom
   `compute_waterfall` module (see `PHANTOM-MODULES.md`); in this deployment
   it correctly returns the documented failure result (`runner_used=
   'compute_waterfall'`, "Optional module 'compute_waterfall' is not
   installed"). To exercise the tier contract locally, the harness provides
   a Tier-1-first stand-in whose Tier 1 is the *real* `OllamaRunner`
   (Tier 2/3 fail fast without keys). Result:

```
[D1] waterfall ANALYSIS      5.3s  tier=tier1_local_ollama model=gemma4-agentic fallback=True cost=$0.0
[D2] waterfall CONVERSATION 26.2s  tier=tier1_local_ollama model=qwen35-fast   fallback=True
```

`OLLAMA_THINK=true` was verified live too: `qwen35-fast` accepted the
forwarded `think` kwarg through litellm 1.113.0 (success, 4.6 s).

## Unit tests

10 new tests cover the env overrides and the think-forward + fallback
wiring (`tests/test_ollama_config.py`, `tests/test_ollama_runner.py`):

```powershell
C:\git\engine-prep\.venv\Scripts\python -m pytest -q
# 202 passed, 1 skipped (baseline was 192 passed, 1 skipped)
```

Caveat: the suite asserts the *default* model mapping. Do not export
`.env.local` into the shell before running pytest, or the `OLLAMA_MODEL_*`
overrides will leak into `OllamaConfig()` defaults.
