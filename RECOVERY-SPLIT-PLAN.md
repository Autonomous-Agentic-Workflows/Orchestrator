# RECOVERY-SPLIT-PLAN.md

The upstream `Orchestrator` repo mixes a general-purpose task-orchestration
engine with a personal **crypto-recovery operation**. This document records,
file by file, everything that must move out of the engine before it could be
pushed public — and why. It was written for the local `unified/prep-public`
branch; nothing here has been executed yet.

The recovery system in brief: the engine coordinates the scan/analysis of
wallet-recovery targets (`ALL_TARGETS.txt` — seed phrases, WIF private keys,
YPRV/extended keys, passphrases), farms analysis out to CrewAI/AutoGen via
Vertex AI, supervises a Node.js "recovery-overseer" service, and exposes it
over REST, MCP, and A2A.

## 1. Directories to move out wholesale

| Path | What it is |
|------|-----------|
| `recovery_overseer/` | Full Node/TypeScript service (Express + Firebase + Gemini): `server.ts`, `src/`, `vite.config.ts`, `tsconfig.json`, `package.json` + `package-lock.json` + `bun.lock`, `firebase-blueprint.json`, `firebase-applet-config.example.json`, `firestore.rules`, `metadata.json`, `btcrecover-reviewer/`, its own `README.md`/`AGENTS.md`/`GEMINI.md`/`ENTERPRISE_MIGRATION.md`, plus a vendored React app. Spawned by `overseer_manager.py` (`OVERSEER_DIR = Path(__file__).resolve().parent.parent.parent / "recovery_overseer"`, `overseer_manager.py:52`) |
| `recovery_data/` | `ALL_TARGETS.example.txt` (sanitized), but the module in §2 reads real `recovery_data/ALL_TARGETS.txt` from the repo when present — 45 wallet addresses across BTC/LTC/DOGE/PPC/SOL |
| `scripts/vertex-recovery-bridge-smoke.py` | Secret-leak smoke test for the recovery flows; also carries `/home/conor-ops` authoring-machine paths |

## 2. Python module to move out

`src/vertex_orchestrator/recovery.py` (489 lines) — class
`RecoveryIntegration`: `analyze_seed_paths` (line 43),
`generate_passphrase_variants` (80), `analyze_scanner_log` (117),
`review_recovery_script` (166), `validate_recovery_config` (191),
`_sanitize_config` (241), `full_status_report` (260), `_detect_coin` (319),
and `load_targets` (334), which parses `recovery_data/ALL_TARGETS.txt`
**inside the orchestrator repo**, extracting seed phrases / WIFs / YPRV
(redacted by default, but `include_sensitive=True` returns raw material).

## 3. Server routes in `src/vertex_orchestrator/server.py` that go with it

| Route | Line (current) | Note |
|-------|------|------|
| GET `/recovery/targets` | 429 | returns the wallet target list; `include_sensitive` flag |
| POST `/recovery/status` | 1607 | hand-builds the recovery repo path from `USERPROFILE` + `OneDrive/ConsolidatedDevelopment/MasterRecovery3` (machine-specific, see §6) |
| POST `/recovery/analyze-seeds` | 1621 | same hardcoded path; sends seed metadata to the AI |
| POST `/recovery/passphrases` | 1636 | passphrase variant generation for brute-forcing |
| POST `/recovery/analyze-log` | 1690 | parses btcrecover scanner logs (sections `SEEDS TO TEST`, `WIF KEYS FOUND`) |
| GET `/overseer/status`, GET `/overseer/mcp/info` | 404, 412 | control plane for `recovery_overseer/` |
| POST `/overseer/start|stop`, `/overseer/mcp`, `/overseer/proxy/*` | 1646–1690 | lifecycle + proxying to the overseer service |

Also to remove: the `log_recovery` / `log_overseer` imports at
`server.py:73` and the corresponding helpers in
`src/vertex_orchestrator/event_log.py:81-94`, and
`src/vertex_orchestrator/overseer_manager.py` (206 lines — starts/stops the
Node service, proxies HTTP/MCP to it).

## 4. MCP tools in `src/vertex_orchestrator/mcp_server.py`

`recovery_status` (74), `recovery_targets` (78, handles
`include_sensitive`), `recovery_analyze_seeds` (88),
`recovery_passphrases` (99), `recovery_analyze_log` (110), their
dispatch arms (403–411), and the overseer tools `overseer_status/start/stop`
(121–131, dispatch 414–418).

## 5. A2A layer (`src/vertex_orchestrator/a2a_router.py`)

`dr-agent` (the disaster-recovery parent agent) and its recovery-specialist
children (`seed_finder`, `passphrase_mutator`, `researcher`) are registered
as built-in agents around lines 491–749, plus the `recovery_scanning`
autonomous loop alias in `server.py` (`/loops/status` fallback catalog,
loop_1). These defaults should move out with the recovery product or be
made dynamically registered instead of built in.

## 6. `master-recovery-hub-2026` GCP project-id references (scrub targets)

`GOOGLE_CLOUD_PROJECT` defaults to this personal project id where unset:

| File | Line (current) |
|------|----------------|
| `src/vertex_orchestrator/server.py` | 385 (`/providers`), 519 (`/devgate/status`), 1329 (`/ai/generate`), 1386 (`/devgate/verify`) |
| `src/vertex_orchestrator/static/index.html` | 293 (dashboard KPI tile) |
| `ARCHITECTURE.md` | 166 ("MasterRecovery4 = GCP project master-recovery-hub-2026") |
| `plan.md` | 81 (gcloud run deploy command) |
| `docs/CLOUD_RUN_DEPLOY.md` | 13, 27 |
| `docs/conor-agent-topology.html` | 424, 444, 1521, 1626, 1923, 1998, 2202, 2239 |
| `.github/workflows/monthly-release.yml` | 57 (BigQuery tables comment) |

Before publishing: replace the server defaults with
`os.environ["GOOGLE_CLOUD_PROJECT"]` (no fallback id), neutralize the docs,
and decide whether `docs/conor-agent-topology.html` (a personal topology
diagram) belongs in a public engine repo at all. Note the `.pyc` copy of
`server.py` in `src/vertex_orchestrator/__pycache__/` is git-ignored and
irrelevant.

## 7. Suggested carve-out shape

1. Create a private `recovery-ops` repo; move `recovery_overseer/`,
   `recovery_data/`, `scripts/vertex-recovery-bridge-smoke.py`,
   `src/vertex_orchestrator/recovery.py`, and
   `src/vertex_orchestrator/overseer_manager.py` there.
2. Replace the recovery/overseer server routes with the same
   try/ImportError pattern used for the phantom modules (see
   PHANTOM-MODULES.md), or move those routes into a plugin module that the
   engine optionally registers.
3. Update `mcp_server.py` tool table and the A2A built-ins.
4. Scrub the `master-recovery-hub-2026` defaults (§6) and add a
   `GOOGLE_CLOUD_PROJECT` required check at startup.
5. Swap the hand-rolled recovery repo pathing in server.py for
   `paths.recovery_repo()` / `ORCHESTRATOR_RECOVERY_REPO` — either in the
   recovery repo itself or as a transitional shim in the engine.
6. Re-run `python -m pytest -q`; no current test imports `recovery.py`
   (`tests/` touches only the routing/runners), so the split is
   test-safe. Run `scripts/vertex-recovery-bridge-smoke.py` once against
   the new recovery repo to prove the sanitization bridge still holds.
