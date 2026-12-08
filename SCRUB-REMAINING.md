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

## 3. `culina_manager.py` (decision pending)

`culina_manager.py` was in the carve list conditionally ("if it only serves
overseer"). It supervises the separate `culina-ai` service, not the recovery
overseer, so the condition did not trigger and the module was kept (its
hardcoded authoring-machine path was replaced with paths.py-aware
resolution). Culina is a personal product name; remove
`culina_manager.py` + `/culina/*` routes + `culina_*` MCP tools + the
`culina` A2A agent before publishing if that product should not be
referenced in the public engine.

## 4. `paths.py` recovery-repository helpers (transitional)

`paths.recovery_repo()` / `recovery_repo_candidates()` remain because the
orchestrator can still be pointed at sibling repositories
(`ORCHESTRATOR_RECOVERY_REPO`). The engine itself no longer parses wallet
targets; drop these helpers in a later pass if the recovery repo coupling
should disappear entirely.
