# Local-user readiness audit
Author: Ethan
Updated: 2026-10-22

## v1.3.0 package qualification — 2026-10-29

The external installed candidate passes122 Python checks, a free execution/recovery/
backup/restore/reopen journey, real comparison/export, and both-theme contrast checks.
Early interruption without image identity stays in history and is excluded from
matched statistics; the identified-interruption case also passes on retained records.
All73 corpus files match grader-v2 calibration, whose62 cases and12 reference passes
are reused. Fresh dependency audits found no known vulnerabilities. No paid calls.
Unfamiliar-developer usability remains pending. See docs/RELEASE_1_3_0.md and
evidence/release-1.3.0/. Public downloads match accepted checksums; a second isolated install passes without
source paths. Restored history/evidence survives removal of temporary source and backup.
v1.3.0 is published; unfamiliar-developer usability remains pending.

## Source grader 2.0 qualification — 2026-10-28

All twelve active task contracts are version2.0. Local qualification passes121 Python
checks,62 isolated reference/negative/variant cases,12 installed reference tasks and
20 installed dashboard browser checks. Prior61 task files are archived;116 existing
evidence files are unchanged. No provider calls or charges. See docs/GRADER_V2.md and
evidence/grader-v2-20261028/. This qualifies the source revision; no new public release
is claimed. Historical release/benchmark entries below retain their original scope.

## Local audit/comparison revision — 2026-10-28

Task/grader audit and matched comparisons from existing results are implemented in
local source. See docs/TASK_GRADER_AUDIT.md, docs/MATCHED_COMPARISONS.md and
`evidence/matched-20261028/checks.json` for tests and limits. The final build, focused
Python checks and20 browser checks pass. Historical corpus/evidence are unchanged;
new provider cost$0. This revision is not packaged or published; the v1.2.1 download
and qualification below remain unchanged.

## v1.2.1 result clarity qualification — 2026-10-27

The installed candidate passes 91 canonical Python tests, 18 browser checks, all 12
reference tasks, real interruption/recovery, backup/restore and public v1.2.0 upgrade
with separate rollback. Package files and historical boundaries are verified. Fresh
dependency audits report no known vulnerabilities. Semgrep has 43 reviewed indicators,
no confirmed vulnerability and 15 rule errors; Pro and the previously unavailable YAML
pack are outside coverage. No model requests or charges occurred. See
[result clarity acceptance](docs/RESULT_CLARITY_ACCEPTANCE.md) and evidence/result-clarity/.
v1.2.1 is published. Unauthenticated downloads match the qualified bytes and checksums;
a fresh public-wheel install passes the full free/recovery/backup journey and all 18
browser checks. See evidence/result-clarity/release-provenance.json. Earlier release
evidence below is preserved.

## v1.2.0 usability release

Release acceptance is complete: 78 local tests, 15 packaged-dashboard browser checks,
12 installed-wheel reference passes, free-first/interruption/recovery journey,
upgrade/rollback, package byte checks and dependency audits. PR #6 is merged and
v1.2.0 is published. Public wheel/source hashes match; a fresh public-wheel install
passes setup and its first free task. The downloaded full journey also passes. See [USABILITY_ACCEPTANCE.md](docs/USABILITY_ACCEPTANCE.md)
and evidence/usability/. No new provider requests or charges; historical records remain
unchanged. The CLI adds optional guidance while the dashboard remains read-only.
The approved current Semgrep scan has 36 reviewed indicators, no confirmed vulnerability,
and partial coverage: 15 rule errors, no Pro and unavailable p/yaml. See the retained
triage and release provenance in evidence/usability/.

## v1.1.0 qualification (preserved)

Status: **QUALIFIED AND RELEASED as v1.1.0 for the documented local target.** Current
local, container, browser, package, upgrade and bounded live integration gates have
evidence. This is not a guarantee that a model completes the 30-second benchmark.
The separate integration fixture permits 120 seconds; its inputs/verifier and all
implementation bytes match the qualified wheel. Historical results remain unchanged.
See CONSTRAINTS.md and evidence/readiness/live-integration/.

| Gate | Current evidence | Status / limit |
|---|---|---|
| Support/security | docs/OPERATIONS.md, SECURITY.md, security/differential reviews and ADR-001 | Local macOS Apple Silicon/Python 3.12; rootless Podman, or Docker with userns-remap (docs/DOCKER.md) |
| Twelve contracts | Current CLI suite: all 12 references PASS; all 12 unsolved controls FAIL; property/contract tests | PASS; four contracts versioned, old scores not rescored |
| Resource isolation | resource-results.json: 14 expected outcomes; workspace-results.json: 128 MiB / 16,384 inode exhaustion and independent verifier | PASS on Podman; runtime/kernel escape immunity not claimed |
| Provider/cost | Actual streaming PASS, nonstreaming PASS, zero-tool FAIL as expected; all 11 charges and persisted usage reconcile to $0.001403188 | PASS on separately versioned 120-second integration contract; three original 30-second timeouts retained |
| Resume/recovery | ID/path/manifest/lock tests, real kill/resume cases, immutable image, corruption tests | PASS for new manifests; legacy resume refused safely |
| API/reporting | Parameterized pagination, complete denominators, typed envelopes, bounded trace reads and known subtotal tests | PASS; legacy unpaged endpoints retained for compatibility |
| Dashboard | Eight packaged-API browser checks, axe clear, keyboard/mobile/error/empty/loading/URL/filter/evidence tests | PASS within documented automated checks; no field metrics or OS zoom certification |
| Privacy/observability | Owner-only root and DB/traces; safe diagnostics; private retention/export guidance | PASS for local threat boundary; raw exports remain sensitive |
| Dependencies/install | Frozen Python 3.12.14 dev install; pip-audit/npm audit zero; clean wheel trial PASS | PASS for dated snapshots; unconstrained future dependency resolution not qualified |
| Upgrade/backup | Real v1.0.1 trial export unchanged after upgrade and backup/restore; 75 packaged files match source; Author Ethan | PASS; candidate package local only |
| Static/differential | Final Semgrep 31 triaged indicators, reviewed diff, fixed legacy-root privacy defect | Partial scan coverage: 15 third-party rule errors, p/yaml unavailable, Community only |
| Test floor | 61 pytest passes, eight browser passes; floor checker flags manually reviewed | See docs/FLOOR_REVIEW.md; automated checker itself still exits 1 |
| Performance | 10,000-row controlled test: JSON 127.95 MB → 1.26 MB, Python allocation 410.86 MB → 15.91 MB | Synthetic local measurement; median query/encoding 1.047 s → 0.391 s |
| Documentation | Operations, recovery/rollback, support, API, ADR and changelog | Current; see skill ledger for applicable work and limits |
| Shipping | PR #5 merged; v1.1.0 published; downloads match checksums/local bytes; downloaded wheel task PASS | PASS; release-provenance.json records immutable commit and hashes |

## Commands and evidence

`uv run --frozen python -m pytest -q`: 61 passes, one dependency deprecation warning
for Starlette's httpx TestClient path. `npm run build --prefix dashboard`: success.
`ABL_BASE_URL=http://127.0.0.1:8767 npm run test:e2e --prefix dashboard`: eight passes.
Real CLI, negative corpus, resource, workspace, dependency, live cost and package records
are retained under evidence/readiness/. No mock response is labelled a live model result.
The local CLI suite reports live scenarios BLOCKED_EXTERNAL because it does not call a
provider. Separate live integration evidence proves BL-19–22 for the selected OpenRouter
model, with stronger checks requiring both configurations to pass the verifier.

The earlier full twelve-task model run remains 8 PASS / 3 FAIL / 1 TIMEOUT, costing
$0.014957188. Readiness spending is separate and fully reconciled: $0.001900464 for the three
30-second timeout attempts plus $0.001403188 for the final integration suite, totaling
**$0.003303652**. No automatic retries. The final wrapper copies the installed package
and changes only the rounding task's version and deadline to 120 seconds. It verifies
that the original installation is unchanged. Streaming took 27.1 seconds, nonstreaming
40.5 seconds, and the zero-tool control failed in 4.9 seconds. This closes protocol/tool/
usage integration, not a new full-corpus score or a passing 30-second nonstreaming result.
All benchmark contracts, original failures and historical model scores remain intact.

## API contract

`GET /api/trials/page?limit=100&offset=0` accepts run_id, provider, model and task_id
filters and returns `{items,total,limit,offset}`. Limits are 1..200; offset is nonnegative.
Newest records come first; compact rows omit evidence bodies. `/api/overview` uses the
same filters. Summary metrics cover all matching terminal trials; chart_trials contains
at most the newest 2,000, with chart_sampled/chart_total disclosure. Facets span the store.
Legacy trial, summary, detail and export routes remain. Unknown measurements stay null.

Compound reads use one SQLite snapshot. HTTP access is read-only, loopback Host only,
foreign Origin rejected, and no-store/security headers applied. Full trace previews are
bounded to 2 MB total / 1 MB per line and signal truncation; symlinks are rejected. Corpus
manifest hashes separate changed-contract comparison groups from legacy unknown identity.

Release: https://github.com/Ethant35/agent-benchmark-lab/releases/tag/v1.1.0 .
Publication verification is recorded in evidence/readiness/release-provenance.json
after upload; the release tag and uploaded assets are unchanged.
