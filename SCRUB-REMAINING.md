# SCRUB-REMAINING.md — items that could not be completed in this branch

Recorded during the recovery carve-out on `unified/prep-public`
(see RECOVERY-SPLIT-PLAN.md and SPLIT-EXECUTION-SUMMARY.md).

## 1. `.github/workflows/monthly-release.yml` (GCP project id)

- **Status**: SKIPPED — blocked by permissions.
- **Detail**: the release notes template at line 57 contains a literal
  `master-recovery-hub-2026` reference ("BigQuery: 6 tables + 3 views in
  master-recovery-hub-2026"). The token used for this branch lacks the
  `workflow` scope, so any change to files under `.github/workflows/` is
  rejected and the commit would not push/apply.
- **Action needed** (by someone with `workflow` scope): replace the line with
  a neutral wording, e.g. "BigQuery: 6 tables + 3 views in
  `<GOOGLE_CLOUD_PROJECT>`", then delete this section.
- Everything else from the RECOVERY-SPLIT-PLAN §6 scrub table was completed:
  `server.py`, `static/index.html`, `ARCHITECTURE.md`, `plan.md`,
  `docs/CLOUD_RUN_DEPLOY.md`, and `docs/conor-agent-topology.html`
  (the latter deleted outright as personal-context leakage).

## 2. Recovery-workspace documents kept under `docs/` (decision pending)

Not listed in the split plan, left in place pending a decision:

- `docs/workspace-organization-report.md` — MasterRecovery3 workspace report
- `docs/workspace-root-map.md` — MasterRecovery3 filesystem inventory
- `docs/deep-research-report.md` — general agent-workflow research (likely fine to keep)

These are no longer referenced by ARCHITECTURE.md. They contain no wallet
data or credentials as far as reviewed, but they are recovery-operation
artifacts; move them to the private recovery-ops repo before publishing if
in doubt.

## 3. `culina_manager.py` and the `overseer` A2A node (decision pending)

`culina_manager.py` was in the carve list conditionally ("if it only serves
overseer"). It supervises the separate `culina-ai` service, not the recovery
overseer, so the condition did not trigger and the module was kept (its
hardcoded authoring-machine path was replaced with paths.py-aware
resolution). Culina is a personal product name; remove
`culina_manager.py` + `/culina/*` routes + `culina_*` MCP tools + the
`culina` A2A agent before publishing if that product should not be
referenced in the public engine.

Similarly, the `overseer` A2A routing node in
`a2a_router.py::register_service_agents` ("Recovery Overseer (Spark Studio)",
keywords include "recovery-jobs") survived because the carve instruction
listed only the dr-agent family for a2a removal and the routing registry
needs a parent for analytics fleet agents. It is a keyword-routing
registration only (no import of the deleted `overseer_manager.py`); rename
or drop it before publishing if the recovery-overseer reference should not
appear in the public router.

## 4. `paths.py` recovery-repository helpers (transitional)

`paths.recovery_repo()` / `recovery_repo_candidates()` remain because the
orchestrator can still be pointed at sibling repositories
(`ORCHESTRATOR_RECOVERY_REPO`). The engine itself no longer parses wallet
targets; drop these helpers in a later pass if the recovery repo coupling
should disappear entirely.
