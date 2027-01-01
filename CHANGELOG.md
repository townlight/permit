# Changelog

> Windows delivery: this package is included in [MSI 1.7.0.1](https://github.com/townlight/townlight/releases/tag/townlight-beta-1-windows-1.7.0.1); [installed acceptance](https://github.com/townlight/townlight/releases/download/townlight-beta-1-windows-1.7.0.1/ACCEPTANCE-Windows-1.7.0.1.md) applies only to the identified artifact. Earlier entries retain their original release context.

License note: versions already released keep the license they shipped with (AGPL-3.0-only); new versions are Apache-2.0 for code and CC BY 4.0 for documents.


## [Unreleased]

### Added

- Implemented the ForkCommons Agent-Ready Standard v1.0 on unreleased `main` (Level 3): runtime discovery (`/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`), operator-managed public-agent policy and shared per-client public rate limit, scoped delegated Bearer tokens, `POST /api/v1/agent/mcp` (tool `permitting_health`), and a bounded persisted audit log.
- Added `install-manifest.json` (Level 1 for the signed Windows 1.13.0.3 MSI; unreleased `main` Level 3), `docs/AGENT-API.md`, and `docs/llms.txt`.
- Added `fastapi>=0.135.0,<1.0.0` and moved the `main` dependency pin to `townlight-core==1.3.0.dev6` (the Windows 1.13.0.3 MSI ships Townlight Permitting 0.3.0+dev.2 with Townlight Core 1.3.0.dev4).
- Added regression tests in `tests/test_agent_ready.py` and an `agent-manifest` CI job.

### Changed

- Closes pre-existing repository debt: all persisted permit intake routes (`POST /api/v1/townlight_permitting/intake/review`, `GET /api/v1/townlight_permitting/intake/{intake_id}`) and configuration-backed requirement lookup routes (`POST /api/v1/townlight_permitting/requirements/lookup`, `POST /api/v1/townlight_permitting/context/development-review`) now always require the staff key (`X-Townlight-Permitting-Staff-Key` matching `TOWNLIGHT_PERMITTING_STAFF_API_KEY` with `X-Townlight-Permitting-Role: staff`), whether or not `TOWNLIGHT_PERMITTING_INTAKE_DB_URL` is configured; refreshes pinned GitHub Actions commit SHAs; and rebuilds `USER-MANUAL.docx` and `USER-MANUAL.pdf` from the updated manual source.

## [0.3.0+dev.2] - Unreleased naming candidate

- Rename the principal distribution/import to the Townlight Permitting identities and pair with Townlight Core 1.3.0.dev2.
- Update renamed cross-product consumers and fresh-install schema identities.
- Fresh-install candidate only; no legacy database upgrade or import shim. Existing data and historical release identities are preserved.
- Signed Windows installer acceptance and publication remain pending; source implementation is not installed verification.


## [0.3.0+dev.1] - Unreleased

- Add migrated configured municipal requirement originals and immutable intake revisions.
- Add Code/Zoning source permission and hash validation, staff review attribution and separate Records copies.
- Use implemented Townlight Core 1.2.1 audit hashing. The historical release artifacts below remain intact.
- Native desktop wiring and unsigned installed acceptance are tracked in the paired Townlight repository; no signing or publication is part of this change.

## [0.2.2] - 2026-05-23

- Narrow truth-repair release. No functional upgrade.
- Exists solely to supersede the false v1.0.0 release from 2026-05-21 in
  GitHub's Latest impression.
- CivicCore pin unchanged.

## [1.0.0] - 2026-05-21

### Changed

- Promoted CivicPermit to an honest v1.0.0 public-use module release after the active-module recovery gate.
- Synchronized package metadata, release verifier, public UI, docs, tests, browser QA evidence, release-gate audit evidence, and GitHub release workflow around the CivicCore v1.1.0 wheel pin.
- Preserved the product boundary: CivicPermit supports permit pre-application and intake readiness, but does not approve permits, make official completeness determinations, calculate official fees, schedule inspections, call live GIS/LLM systems, write back to a permitting system, or act as a system of record.

## [0.2.0] - 2026-05-11

### Changed

- feat(deps): bump civiccore pin to v1.1.0 and use shared `staff_key_gate` for timing-safe staff review queue auth.

## [0.2.0] - 2026-05-10

- Demoted the false v1.0.0 release label after the external CivicSuite audit found this module is a recovery/foundation module, not a canonical spec-complete v1 product.
- Preserved the useful recovery work while resetting the public package version to 0.2.0.
- Kept the CivicCore v1.0.0 wheel dependency at that time and pinned it with SHA256 for release integrity.
- Supersedes the prior public v1.0.0 posture; do not treat v1.0.0 as production-ready or spec-complete.

All notable changes to CivicPermit will be documented in this file.

The format follows Keep a Changelog, and this project follows Semantic Versioning.

## [Unreleased]

## [0.2.1] - 2026-05-21

### Corrected

- Corrected the false v1.0.0 release label after the independent CivicSuite release-integrity audit found CivicPermit does not meet the Section 2 FINISHED and SHIPPING bar.
- Set the honest current label to v0.2.1 and superseded the mistaken v1.0.0 posture without deleting the historical record.
- Current classification: deterministic scaffold; no real AI layer, full frontend, Alembic migrations, real municipal data/search, or public-use gate.
- CivicPermit must not be described as finished, shipping, city-ready, product-ready, or public-use ready until a future independent audit signs off against the full Section 2 gate.

## [1.0.0] - 2026-05-07

### Recovery note

- The `1.0.0` label was checked through the suite release-recovery pass with a
  fresh local release gate and live browser QA. Treat the original release date
  as historical; the recovery evidence is recorded in
  `docs/release-recovery-status.md`.

### Added

- Staff review queue workflows for persisted deficient intakes, manual staff queue creation, queue listing, status updates, and queue summary counts.
- Adversarial local integration mock endpoint for CivicZone/CivicCode context, spoofed roles, attempted permit approvals, official fee attempts, stale source context, and partial context failures.
- v1.0.0 release verification surfaces, WSL verification path, and current-facing docs for shipped staff review queues.

### Changed

- Published CivicPermit release surfaces at `1.0.0`; the later suite
  release-recovery pass records fresh verification evidence.
- Updated public UI copy, root health/status copy, docs, release gate, tests, and build artifact checks to the v1.0.0 contract.

## [0.1.2] - 2026-05-07

### Added

- Production-depth intake persistence slice with `CIVICPERMIT_INTAKE_DB_URL`, persisted permit requirement records, persisted intake review records, and retrieval by `intake_id`.
- Staff-role gate for persisted intake create/read routes when intake persistence is configured.
- Development-review context contract that returns review-required permit intake context with optional CivicZone and CivicCode context IDs.

### Changed

- Aligned CivicPermit's release gate, CI install path, docs, and health-contract test with the then-published CivicCore v1.0.0 wheel.
- Updated public UI copy to v0.1.2 and removed static no-op/editable controls from the sample intake view.
- Documented the CivicCore v1.0 wheel prerequisite for clean local installs.

## [0.1.1] - 2026-04-28

### Changed

- Aligned CivicPermit to `civiccore==0.3.0` while preserving the v0.1 permit intake foundation behavior.
- Updated release gates, CI wheel install, docs, tests, and browser-visible version copy for the v0.1.1 compatibility release.

## [0.1.0] - 2026-04-27

### Added

- Professional repository scaffold, documentation, issue templates, PR template, and release gates.
- FastAPI runtime foundation with root, health, and public UI endpoints.
- Deterministic permit requirement lookup helper.
- Intake-readiness review helper with permit-counter staff review boundary.
- Submittal outline helper with human-review requirement.
- Records-ready permit-intake export checklist.
- Accessible public sample UI at `/civicpermit` with browser QA coverage.
