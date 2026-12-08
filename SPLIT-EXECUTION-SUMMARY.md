# SPLIT-EXECUTION-SUMMARY.md

Execution record for the recovery carve-out described in
`docs`-adjacent `RECOVERY-SPLIT-PLAN.md`, performed on branch
`unified/prep-public` (base `e1c2dc1`). The plan is preserved as
historical guidance; this file records what was actually executed.

**Baseline before the split**: `191 passed, 1 skipped` (the skip is
`tests/test_sse_stream.py`, which self-skips when the phantom `agent_bus`
module is absent — expected, see PHANTOM-MODULES.md).

**After the split**: `192 passed, 1 skipped` (`.venv\Scripts\python -m pytest -q`).

## 1. Files deleted from the branch

| Path | Notes |
|------|-------|
| `recovery_overseer/` (60 files) | Full Node/TypeScript recovery-overseer service (`server.ts`, `src/`, vendored React app, `btcrecover-reviewer/`, Firebase rules, package locks) |
| `recovery_data/ALL_TARGETS.example.txt` | Wallet target list template |
| `src/vertex_orchestrator/recovery.py` | 489-line `RecoveryIntegration` class incl. `load_targets()` parser |
| `src/vertex_orchestrator/overseer_manager.py` | 206-line Node sub-service supervisor |
| `scripts/vertex-recovery-bridge-smoke.py` | Secret-leak smoke test with authoring-machine paths |
| `docs/conor-agent-topology.html` | Personal-context leakage: personal GCP project ids, WSL2 hostnames, `/home/conor-ops` paths, full private agent topology. Deleted outright (per carve instruction) |

Carve commit `bd35837`: 74 files changed, 65 files deleted, ~22,100 lines removed.

**Kept — judgment call**: `culina_manager.py`. The carve list said delete
"if it only serves overseer"; it supervises the separate `culina-ai`
service, not the recovery overseer, so the condition did not trigger. It
stays, with its hard-coded path removed (section 4) and a
remove-before-publish decision recorded in SCRUB-REMAINING.md.

## 2. Code changes (no other module imported the carved ones)

- `server.py`
  - Removed route `GET /recovery/targets` and POST routes `/recovery/status`,
    `/recovery/analyze-seeds`, `/recovery/passphrases`, `/recovery/analyze-log`
  - Removed `GET /overseer/status`, `GET /overseer/mcp/info`, and POST
    `/overseer/start`, `/overseer/stop`, `/overseer/mcp`, `/overseer/proxy/*`
  - Removed `log_recovery` / `log_overseer` imports; loop catalog no longer
    aliases `recovery_scanning` (loop_1 renamed "Scheduled Scanning");
    `/loops/trigger` default loop id is now `loop_1`
  - Startup endpoint banner no longer advertises `/recovery/*`, `/overseer/*`
- `event_log.py` — deleted `log_recovery()` and `log_overseer()` helpers
  (generic `log_event(category=...)` keeps working; tests use
  `log_event("recovery", ...)` to log into the generic category)
- `mcp_server.py` — removed 8 tools and their dispatch arms:
  `recovery_status`, `recovery_targets`, `recovery_analyze_seeds`,
  `recovery_passphrases`, `recovery_analyze_log`, `overseer_status`,
  `overseer_start`, `overseer_stop` (culina_* and all engine tools remain)
- `a2a_router.py` — removed the `dr-agent` built-in service agent, the
  recovery-specialist fleet parent mapping (`seed_finder`,
  `passphrase_mutator`, `researcher`, et al.), and the `disaster-recovery`
  keyword inference entry. The `overseer` and `culina` A2A routing nodes
  remain (routing-only registrations, no code dependency; see SCRUB-REMAINING.md)

Grep confirms nothing in `src/` or `tests/` imports the deleted modules.

## 3. master-recovery-hub-2026 / GCP scrub table

| File:line (plan) | Status |
|------|--------|
| `src/vertex_orchestrator/server.py:385` (`/providers`) | DONE — `os.environ.get("GOOGLE_CLOUD_PROJECT", "")` |
| `src/vertex_orchestrator/server.py:519` (`/devgate/status`) | DONE — empty default |
| `src/vertex_orchestrator/server.py:1329` (`/ai/generate`) | DONE — empty default + 400 when neither API key nor project env is set |
| `src/vertex_orchestrator/server.py:1386` (`/devgate/verify`) | DONE — empty default |
| Startup validation | DONE — `validate_startup_environment()` raises when `GOOGLE_CLOUD_PROJECT` is unset; called from `run_server()` |
| `src/vertex_orchestrator/static/index.html:293` | DONE — placeholder text "set GOOGLE_CLOUD_PROJECT" |
| `ARCHITECTURE.md:166` | DONE — the "Recovery Operation Context" section containing it was deleted with the carve commit |
| `plan.md:81` | DONE — replaced with `<GOOGLE_CLOUD_PROJECT>` |
| `docs/CLOUD_RUN_DEPLOY.md:13,27` | DONE — `<your-gcp-project-id>` placeholders |
| `docs/conor-agent-topology.html` (8 refs) | DONE — file deleted |
| `.github/workflows/monthly-release.yml:57` | **SKIPPED — workflow scope.** Token lacks `workflow` scope; edit recorded in SCRUB-REMAINING.md |

## 4. Hardcoded authoring-machine paths replaced (paths.py-aware)

| Location | Before | After |
|----------|--------|-------|
| `server.py` `/telemetry/recent` (~593) | `/home/conor-ops/logs/telemetry.jsonl` | `_paths.telemetry_log_file()` (`ORCHESTRATOR_TELEMETRY_LOG` override, default `<user_home>/logs/telemetry.jsonl`) |
| `server.py` `/telemetry` POST (~1399) | writes to `/home/conor-ops/logs/` | same helper, parent mkdir |
| `server.py` `/ai/generate` env search (~1203) | `/home/conor-ops/.env` | `_paths.user_home()/".env"`, `~/.env`, `.env` |
| `server.py` `/execute` file_path confinement (~1556) | inline `USERPROFILE` + `OneDrive/ConsolidatedDevelopment` | `_paths.allowed_base()` + `_paths.is_within()` |
| `a2a_router.py:44` `HUB_STATE_FILE` | `/home/conor-ops/.agent-hub-state.json` | env override else `_paths.user_home()` |
| `a2a_router.py:49` `FLEET_CONFIG_FILE` | `/home/conor-ops/MasterRecoveryAgents/config/agents.json` | env override else search `_paths.development_bases()`, else `<user_home>` |
| `culina_manager.py:53` `CULINA_DIR` | `/home/conor-ops/culina-ai` | env override else development bases, else `<user_home>` |
| `ARCHITECTURE.md` run snippet | `cd C:\Users\jayla\OneDrive\...` | `<repo-root>` |
| `tests/test_sse_stream.py` comment | `/home/conor-ops` mention | neutralized |

`paths.py` itself keeps `user_home()`-relative defaults — no literal
`/home/...` or `C:\Users\...` strings remain in `src/` or `tests/`.

## 5. Test coverage changes

Before: 191 passed, 1 skipped. After: **192 passed, 1 skipped.**

Removed / rewritten:
- `tests/test_event_log.py` — deleted `test_log_recovery`, `test_log_overseer`
  (helpers carved out) — **2 tests removed**
- `tests/test_a2a_router.py` — `test_register_service_agents` now expects 12
  built-ins and asserts `dr-agent` is absent; `test_fleet_agent_parent_assignment`
  expects unlisted fleet agents (incl. `seed_finder`) to default to the
  `vertex-orchestrator` parent. All other dr-agent/seed_finder references in
  this file are self-contained hierarchy fixtures and are unchanged
- `tests/test_mcp_server.py` — inverted tool-list assertions: recovery/overseer
  tools must be absent
- `tests/test_server_extensions.py` — loop-fallback test renamed to
  "Scheduled Scanning"; trigger-by-name moved from `recovery_scanning` to
  `code_review`

Added:
- `tests/test_server_extensions.py::test_ai_generate_vertex_requires_project_or_key`
  (400 without API key/project) and a `GOOGLE_CLOUD_PROJECT` pin on the
  Vertex generation test
- `tests/test_paths.py` — 2 cases for `paths.telemetry_log_file()`

## 6. Commits on `unified/prep-public`

| Commit | Subject |
|--------|---------|
| `bd35837` | carve: remove crypto-recovery/overseer code from the engine |
| `8415242` | scrub: remove master-recovery-hub-2026 GCP project-id fallbacks |
| `d3ab539` | test: cover GOOGLE_CLOUD_PROJECT required-env guard in Vertex branch |
| `e6ea1e8` | paths: route every remaining filesystem boundary through paths.py |

## 7. What remains (before publication)

See SCRUB-REMAINING.md for details:
1. `.github/workflows/monthly-release.yml:57` — one `master-recovery-hub-2026`
   string survives; needs `workflow`-scoped token.
2. Recovery-workspace docs under `docs/` (`workspace-organization-report.md`,
   `workspace-root-map.md`) — kept pending a decision.
3. `culina_manager.py` + `/culina/*` + `culina_*` MCP tools + `culina` A2A
   node — kept per carve condition; delete before publish if the personal
   product name must not appear.
4. Phantom modules (`compute_waterfall`, `dcc_governance`, `autonomous_loops`,
   `agent_bus`) remain feature-flagged off as documented (option 3,
   PHANTOM-MODULES.md) — untouched by this split.
5. `paths.recovery_repo()` helpers retained as the transition point for the
   private recovery-ops repo (plan §7.5).
