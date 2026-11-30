# Creatidy Kernel

**Democratize software development with AI.**

Creatidy Kernel is a local-first work controller for engineering with existing AI harnesses. It is
for individual creators and small teams with limited money, subscription quota, time and attention.
The objective is an accepted result including verification, review and fixes, not the cheapest token.

The owner's 2026-10-26 revision defines [one work-control core with complementary pull/push modes](docs/architecture/target.md)
and independently bound tracker, SCM, CI, knowledge, harness and resource drivers.
[ADR 0012](docs/adr/0012-unified-work-coordination-and-drivers.md) and its
[backlog/impact publication plan](docs/architecture/backlog-alignment.md) were integrated through
[PR #104](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/pulls/104) at
`ace7175e087cd70e207594f5631c8f4f70fabfd4`; architectural acceptance does not establish implemented features.
Current canonical publication and delegated consistency acceptance receipts are in
[#103](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/103). Basic work coordination must complement existing Kilo
configuration without requiring Router gateway interception; strict routing/pin/admission profiles
still require actual proven compatibility or refuse. Neither Console nor an IDE plugin is mandatory.
Ordinary feature development requires verified architecture/backlog alignment; the owner's
2026-10-27 mandate delegates that objective acceptance and subsequent normal `/loop` continuation.

**Status: deterministic domain, durable persistence, bounded Forge and Codex Runtime adapters,
an offline two-node CLI reference flow, bounded TaskSpec support for two frozen real tasks,
and a trusted-local Forgejo ordinary Program SDK for cooperative pull and managed push.**
The code includes immutable Program intent, legal domain commands, single-controller SQLite history
and rebuildable projections, an external-operation journal/outbox with a synthetic effect seam and
content-addressed artifacts, plus a replaceable resource allocator. Synthetic Runtime, Workspace and
authority fixtures exercise execution and candidate submission without a live harness. Their
trusted-development mode is not an OS/container security boundary for hostile code; real isolation
requires an existing sandbox and scoped credentials. The Forgejo reference adapter includes optional
HTTPS and conditional Git transports for trusted-controller use; if explicitly configured and invoked,
these can contact Forgejo and perform authorized branch, push and PR effects. The optional Codex
app-server adapter starts a native thread and turn only when a trusted caller supplies a durable
Operation claim, pinned Codex version and matching generated-schema method inventory, resolved
inputs and workspace collection. The native handshake does not advertise supported methods. Unknown
starts cannot be retried blindly; an accepted thread/turn handle must be stored before waiting, and missing
recovery or generated-turn identity remains unknown. It neither isolates hostile workers nor accepts
their results. The package does not schedule arbitrary Programs on its own.
The PR effect uses Forgejo AGit to submit the authorized full commit SHA to the target base with a
fresh Operation topic. It requires a validated creation receipt and an authoritative read-back of
the PR's repository, base branch and current exact head; an uncertain push is not retried blindly.
This is not a merge or deployment capability. The AGit creation mechanism is covered by synthetic
adapter conformance, not a claimed live integration test.

The SQLite adapter accepts databases only in an existing data directory validated as one supported
native local Linux filesystem mount. The database and its WAL/SHM/journal siblings must share that
mount; file-only mounts, split sidecars, OverlayFS, tmpfs, ramfs, checkpoint-disabled F2FS, and
network filesystems are rejected. It uses one SQLite connection explicitly opened with
`cache=private` and `locking_mode=EXCLUSIVE`, retained for the store's lifetime. Startup reports the
directory/mount identity, SQLite runtime, and required pragma checks. The adapter does not impose a
blanket SQLite version minimum.

Only the creating process and thread may use or close the store. After `fork()`, a child must not
use or finalize the inherited SQLite connection; it must remain inert and then `exec` or `_exit`.
When the controller process exits, SQLite releases its process-owned lock so a fresh controller can
recover the database even while an inert child still holds inherited descriptors.
The host must not remount, replace or move the data directory while the store is open; close the
store before changing its storage topology.

## Why A Kernel?

A coding agent does the work. Kernel is being designed to retain the intent, authority, durable
state and evidence that make a sequence of engineering work reliable, even when an agent crashes
or a model is replaced. The goal is fewer wasted attempts and owner interruptions, not just cheaper
tokens. It is not a new coding agent, IDE or general multi-agent framework.

The target controls existing harnesses through documented, version-evidenced adapters; it does not
rebuild their model-tool-result loop or operate by clicking an IDE. Source, control-plane state,
policies and outcome history can stay self-hosted; only explicitly chosen cloud integrations require egress.
There is no mandatory telemetry. These are architecture commitments, not a claim that all adapters
already exist.

[Scarcity Router](https://forgejo.creatidy.com/BioMedical-IT/scarcity-router) owns execution sources,
private quota/telemetry, selection/admission policy and the provider gateway. Today the optional
`ScarcityRouterAllocator` consumes its model recommendation interface, **not the execution gateway**;
the bounded live composition then uses native Codex and one configured binding. The agreed target is
dynamic Router-backed harness inference within the route-enabled profile, with an explicit user pin
as an exception, not a permanent hand-maintained model table. Basic work coordination and externally
configured pull clients do not require that profile; they cannot claim its guarantees. The offline
example remains a FixedAllocator proof.

[Model Intelligence](https://forgejo.creatidy.com/Creatidy/model-intelligence) owns versioned external
model/interface/benchmark/public-offer evidence, not private balances or routing. Router normally
consumes it; Kernel will retain the utilized knowledge reference. Console will consume state served
by each product owner and forward authorized commands, not query Kernel SQLite or own scheduling,
ranking or permissions. Separate products do not imply four services, a broker or shared database.
Public dependencies may be reused; no private `creatidy-onprem` is required for the public operator.

[ADR 0007](docs/adr/0007-shared-harness-routing-observability.md) records the owner's 2026-10-04
shared-architecture direction and source availability. [The coverage roadmap](docs/architecture/successor.md)
maps the accepted AC4 baseline separately from observed evidence and registered work still to prove.
The trusted-local ordinary SDK composes durable Program execution and exact-subject product review with
the existing bounded adapters. Synthetic installed journeys do not establish live provider, rich routing,
gateway, hostile isolation, complete costs or Console integration. No Creatidy cloud account is required
by the target architecture.

## Development Authority

[Forgejo](https://forgejo.creatidy.com/Creatidy/creatidy-kernel) is canonical for source, issues,
pull requests and development CI. Forgejo is also the first reference forge behind the existing
neutral Forge port; autonomous runtime integration remains planned. GitHub is the
[public mirror](https://github.com/creatidy/creatidy-kernel), not the place to develop a second fork
of the project. Integration targets `develop`; `main` promotion and release tags remain human-owned.
No package or release is published by A0.

Repository commands are `/implement-issue`, `/review-pr`, `/finish-pr` and `/loop`;
see [AGENTS.md](AGENTS.md) and the repository-local `.kilo/command/` files. Standalone
implementation requires one owner-selected issue; review is read-only and finish performs
bounded remediation without merging. Only an explicit owner `/loop` invocation delegates
fresh canonical issue selection, independent review, approved Forgejo PR merge into `develop`,
verified acceptance/issue closure and continuation. The primary context is the sole orchestrator
in one normal checkout by default, with a locally excluded delivery ledger and a default maximum of
ten whole-PR reviews per issue delivery. A specific owner-authorized task may use an isolated
temporary worktree to preserve another active checkout. No external controller, cross-repository mutation or Scarcity
Router operation is used for this development workflow. It does not implement the product runtime,
authorize product GO, touch `main`, release or deploy. A workspace reload may be needed to load
changed commands or the read-only `pr-reviewer` agent.

## Run The Foundation

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). From a checkout:

```sh
uv sync --locked
uv run --locked python examples/fixed_allocation.py
uv run --locked pytest tests/test_resources.py
```

The example prints a configured allocation; it makes no model call or reservation. Tests need no
Forgejo server, Scarcity Router, Prefect, M5-B or private Creatidy infrastructure. Dependency setup
needs access to the configured package index unless already cached; the tests and example run offline.
On systems without Make, the individual commands are listed in [CONTRIBUTING.md](CONTRIBUTING.md).
The complete CI gates are `make check` and `make package-check`: native-sensitive tests run separately,
and the remaining test suite runs once against the wheel rebuilt from the sdist. During development,
run the focused tests relevant to the change rather than duplicating the full CI run locally.

SQLite persistence tests require a verified native local Linux filesystem. They use pytest's temporary
directory by default; if it is on a rejected filesystem, set `CREATIDY_TEST_STORAGE_DIR` to a
directory on a supported native mount. CI selects a dedicated directory under the checkout; the
adapter verifies its topology before opening SQLite.

## Reference CLI

The installed `creatidy-kernel` command delegates lifecycle decisions to a shared application layer.
The default scenario is entirely offline: a durable deterministic runtime produces two small Git
commits in a disposable local repository, controller-owned checks verify exact content, and the
Forgejo adapter creates a synthetic PR against a durable local forge fixture. This is not a live
Forgejo PR or paid model call, and deterministic verification is not an independent model review.

```sh
uv run --locked creatidy-kernel reference --data-dir /path/on/native-disk/reference --approve
uv run --locked creatidy-kernel export --data-dir /path/on/native-disk/reference
```

`--approve` explicitly authorizes only this fixed two-node scenario. The first accepted artifact is
an explicit input to the second WorkUnit. Reusing the same data directory resumes or inspects that
same Program rather than starting another one. The SQLite filesystem restrictions above apply.
The JSON export contains Attempt and operation identities, acceptance/evidence bindings and unknown
resource consumption; unknown usage is not reported as zero. Local records remain user-owned.

For recovery exercises, add `--fault commit`, `--fault send`, or `--fault receipt`, then repeat the
command without `--fault`. Delivery intent, a committed delivery claim, a runtime receipt, and
engineering acceptance remain distinct. An uncertain effect is reconciled before any retry; a lost
PR reply without a recoverable reference remains unknown rather than creating a replacement PR.
`lost-context` exercises unavailable runtime recovery; `pr-commit`, `pr-send`, and `pr-receipt`
exercise the separate PR delivery boundaries. These faults operate only on the offline fixture.

The reference uses **trusted-development mode**, not a sandbox. Its local synthetic runtime has no
provider or owner credentials. Same-UID live workers must not be presented as isolated from control
state or owner secrets. No reference command can merge or deploy.

The supplementary live composition is `run_live_reference` in
`creatidy_kernel.adapters.reference_live`, not a default CLI mode. It requires explicit owner and
trusted-development acknowledgments, a version-pinned `CodexConnection` with finite RPC timeouts,
either a fixed allocation or an external `ResourceAllocator`, and a scoped `ForgejoForge` supplied by the trusted caller. It does
not load credentials. Use a disposable account/repository without broad owner credentials.

Before opting in, create a controller-owned bare `object_source` outside the worker workspace and
configure `ConditionalGitTransport` to use that same directory. Seed the disposable remote
`develop` branch with the deterministic empty commit produced by `reference_commit(object_source,
b"")`; the runner verifies the base and never initializes or updates the remote base itself. Accepted
commit objects are reconstructed from verified durable bytes in the bare source before AGit delivery.
This setup is deliberately specific to the reference scenario, not a general repository importer.

## Bounded Tasks

`creatidy-kernel task` composes the existing allocator, Codex runtime, controller-owned Git
candidate, bounded verification and AGit delivery for a frozen, controller-owned task registry.
Task `143` represents `BioMedical-IT/scarcity-router#143`: a test-only cancellation-race repair
with one allowed changed path, `tests/test_e2e_execution.py`. Task `166` represents
`BioMedical-IT/scarcity-router#166`: real-pipe fake-process feeder shutdown/descriptor ownership
with one allowed changed path, `tests/test_openai_codex_acquisition.py`. Its registration is
support only, not execution authorization; that support is integrated through PR #43. Any live task
still needs fresh zero-inference readiness and separate owner authorization. This is
**not arbitrary autonomous issue execution**. Issue prose cannot create a task or alter its
authority. There is no workflow DSL, scheduler or general agent framework, and no automatic merge
or deployment.

Infrastructure configuration must be provisioned before these commands. The following illustrates
the public CLI contract, not authorization to perform the first live execution:

**Execution boundary:** public operator support is integrated through PR #45. Historical coordinated
private-operator rollout and preflight #34 are no longer current prerequisites. #34 closed as
`INFRASTRUCTURE_BLOCKED`; #39 closed as `TASK_STALE`, not successful live acceptance. Readiness is
neither owner approval nor proof of the full shared architecture. Current lifetime, verification,
source and budget deviations are [registered blockers](docs/architecture/successor.md#first-priority-deviations),
not hidden by documentation acceptance. These examples grant no model/task, merge or deployment authority.

```sh
uv run --locked creatidy-kernel doctor --task 143
uv run --locked creatidy-kernel task preflight --task 143 --json
# Only after separate owner authorization, pin the exact base reported by preflight:
uv run --locked creatidy-kernel task run \
  --task 143 --expected-base <exact-preflight-sha> --approve --trusted-development
# Optional: add --deadline UNIX_SECONDS to pin an explicit finite run deadline.
uv run --locked creatidy-kernel task status
uv run --locked creatidy-kernel task export
```

The normal path needs no local Scarcity Router checkout and no `creatidy-onprem` access:
the controller acquires its own read-only source cache from the TaskSpec canonical
repository, discovers Codex on `PATH`, and selects user-local state defaults. An explicit
`--repo` remains an advanced override. Preflight and every new native admission share the same
local canonical-origin, clean-checkout, exact-base and frozen structural-baseline gate. Dispatch
does not run the network/Router/Codex preflight. Readiness is never reused as execution authority.

Preflight is quota-free: it validates runtime configuration, source/state suitability, exact base,
frozen structural assumptions, allowed paths and verification command shapes; probes the pinned
Codex version/schema and app-server initialization; requests a Router recommendation constrained
by the controller binding; and checks Forge read/config readiness. It never starts a model thread
or turn, writes Forge state, or runs the post-candidate eight-repeat verification plan. A blocked
preflight exits nonzero. Readiness is `READY_FOR_LIVE_TASK`, not owner execution approval, a quota
reservation or a guarantee that external infrastructure cannot change before dispatch. Human output
and `--json` are supported. The schema-1 JSON contains `status` (`READY_FOR_LIVE_TASK` or `BLOCKED`),
`ready`, `task_id`, `task_digest`, `repository`, `exact_base_sha`, `base_ref`, `blockers` and `evidence`.
Blockers contain a typed `reason`, safe `fields` (key names only), and an optional safe closed
`category` (for example Router and source diagnostic sub-classifications). Reasons classify
configuration,
source, state, task baseline, Codex, Router and Forge readiness failures. `inference_performed`,
`forge_writes_performed` and `execution_authorized` are false. Operators must require both a zero
exit status and readiness before using `exact_base_sha` for a separately authorized run.
Initialization does not attest authenticated model execution; the Codex evidence reports
`authentication_attested: false`. Operator credential provisioning remains a separate prerequisite.
Preflight does not repair control state: an existing database must be checkpointed with no active
or unreconciled WAL/SHM/journal sidecars. Such state returns `state_not_ready`; do not delete sidecars
to force readiness. Offline status/export use the normal store opening/closing path without
dispatching work. Runtime-effect reconciliation remains owned by the bounded run/recovery path.

Task work treats the source as read-only: normal operation uses the controller cache acquired
from the TaskSpec canonical repository. Cache acquisition/refresh does write local files; preflight
and dispatch check explicit `--repo` identity. Work happens in a disposable clone;
the controller itself creates the candidate commit from the workspace tree. The base is durably
frozen, and recovery uses that exact base even if a source branch moves. Changed paths must remain
inside the task's frozen allowed set for acceptance. That is not a worker sandbox. Verification
now validates trusted evidence in order and rejects changed-path/structural preconditions before
candidate commands; trusted-development capture still truncates after buffering output.
[#50](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/50) and
[#56](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/56) cover safe preconditions,
isolation and full execution bounds. Task-owned argv-only commands have per-command timeouts.
Task `143` retains targeted cancellation checks, exactly
eight repeated targeted runs, and one `make check`. Task `166` checks `SafeTermination`, the acquisition
module, exactly eight repeated module runs, and `make check`. A closed typed structural seam selects
the task-specific baseline; #166 also preserves real pipe/non-blocking feeder structure and existing
test assertions. Structural checks reject obvious test weakening; semantic correctness, including
the forced-interleaving proof of unsafe baseline and corrected ownership, remains subject to
independent review. After verification the workspace must be
Git-clean for tracked and non-ignored untracked state; ignored cache artifacts remain ignored.

### Runtime Configuration

Kernel owns one typed, immutable parser for the following neutral infrastructure contract:

| Key | Requirement |
| --- | --- |
| `CREATIDY_KERNEL_ROUTER_URL` | Router origin; verified HTTPS, or HTTP on a literal loopback address only |
| `CREATIDY_KERNEL_ROUTER_KEY` | Optional Router bearer credential |
| `CREATIDY_KERNEL_RUNTIME_BINDING` | Exact controller assertion `provider/model[/effort]` |
| `CREATIDY_KERNEL_CODEX_BIN` | Optional absolute Codex executable; discovered from `PATH` when unset |
| `CREATIDY_KERNEL_CODEX_VERSION` | Optional exact Codex version; probed from the resolved binary when unset |
| `CREATIDY_KERNEL_FORGE_API` | HTTPS Forge API URL ending in `/api/v1` |
| `CREATIDY_KERNEL_FORGE_REMOTE` | HTTPS Git remote on the same origin, matching the exact task repository with `.git` |
| `CREATIDY_KERNEL_FORGE_TOKEN` | Required scoped Forge credential |
| `CREATIDY_KERNEL_FORGE_ASKPASS` | Optional absolute Git askpass executable |
| `CREATIDY_KERNEL_SOURCE_REPOSITORY` | Optional advanced source override; default is the controller-owned canonical cache |
| `CREATIDY_KERNEL_STATE_DIRECTORY` | Optional absolute control-state directory; default is user-local XDG state |

The process environment or an explicitly provided mapping feeds the parser, then typed configuration
feeds live components. Missing/invalid configuration is reported by key name, not value. Credentials
are excluded from configuration repr, logs and evidence, and are never task data or CLI arguments.
Explicit `--repo` and `--data-dir` override the optional profile path defaults. Status/export are
offline state operations: they require a state directory but no runtime credentials or Router access.
Secret management and deployment remain **operator-owned**: public Kernel neither decrypts owner
infrastructure nor stores deployment details; the optional generic SOPS profile adapter below covers
only a user-supplied profile and the user's own SOPS key environment.

For an explicitly authorized SOPS profile transition, `creatidy-kernel config migrate-sops --source
/absolute/old.yaml --destination /absolute/new.json` rotates into a new encrypted JSON file without
overwriting the source or destination. Rollback means selecting the unchanged original profile; retain
its keys. SOPS and the original key are required, and external key services may involve network access.
See [profile migration and recovery](docs/architecture/migration.md#platform-storage-and-profile-reception-g13)
for prerequisites, failure handling and the limits of synthetic evidence.

Runtime configuration describes executable infrastructure. `TaskSpec` separately owns repository,
base branch, allowed paths, instructions and acceptance/verification authority. The parsed runtime
binding constrains which Router recommendation can become an Allocation; its exact configured
`provider/model/effort` tuple also supplies trusted Codex `supported_efforts`. A binding without
explicit effort supplies no effort support; null is distinct from the literal effort `"none"`.
A Router recommendation never creates runtime capability or execution authority.

Codex receives a closed controller-built operational environment (`HOME`, `PATH`, locale and temp
entries only), derived from the supplied configuration mapping. Controller credentials and unrelated
ambient secrets are not inherited. Execution requires explicit owner approval and a
**trusted-development** acknowledgment; workspace-write mode is not hostile-worker isolation.
Uncertain dispatch or PR delivery remains unknown until reconciled and is never blindly retried.

Provision `HOME` in the supplied mapping as an absolute, existing accessible directory for the
intended native Codex configuration. `PATH` is the supplied value (absolute, nonempty components)
or the controller's standard `os.defpath`, not an ambient factory lookup. Optional `LANG` and
`LC_ALL` must contain no control characters; optional `TMPDIR` must be an absolute, existing writable
directory. Only supplied `HOME`, `LANG`, `LC_ALL` and `TMPDIR` are copied. The factory never merges
an unrelated ambient environment; controller-owned verification also uses closed operational values.

`task run --deadline UNIX_SECONDS` records an absolute deadline no more than one hour ahead. A new
task defaults to 55 minutes ahead; recovery without `--deadline` retains the original deadline and
rejects envelope/version/mode/source changes. The CLI keeps its dedicated owned connection open
while running/waiting and advances the same recorded turn, rather than closing after one step.
Expiry and Ctrl-C journal cancellation separately; lost replies are never blindly reissued. Target
terminality is not interrupt-delivery or descendant-settlement proof, and cancellation is not rollback.
Ctrl-C is deferred across finite framed RPCs so the original receipt can be cancelled before owned
teardown; framing/transport failures still leave delivery uncertain. A durable receipt published
before a crash can bind the cancellation target without rewriting its intent or resubmitting work.
Cancellation before Attempt preparation remains a stable no-dispatch result; recovery never
reactivates allocation or execution and does not delete the original envelope or stop intent.
Expired work remains observable but cannot be newly dispatched or accepted; checks and admission
use actual decision times. This is a synthetic-proved owned-session repair, not detached supervision
or a live conformance receipt. Verification commands have finite timeouts and shared retained-output
limits. Configured work envelopes cover Attempts, review, remediation, retries, verification, tools,
helpers and auxiliary admissions, including the installed paths' single PR publication. These are
mechanical work limits, not a monetary charge or a hard bound on unobserved inference inside an
external client. [#48](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/48) supplies the
bounded owned-session repair. [#53](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/53)
and PR #85 are closed not implemented; their post-expiry diagnostic proves the historical strict
native-effect expiry was not achieved, not that the accepted task-level baseline is implemented.
Strict native-effect expiry remains explicitly unsupported.
Native-shaped offline fixtures are not live model or remote-Forge acceptance.

### Trusted-Development Expiry Boundary

In the current trusted-development Codex path, the persisted deadline prevents new Kernel-controlled
dispatch/acceptance and triggers cancellation; it does not atomically revoke a native process's
filesystem or subprocess syscalls. Local effects may occur while the active process group is being
terminated. A stop/interrupt acknowledgement is not settlement, and cancellation is not rollback.
The accepted contract requires acceptance/publication to remain blocked while outcome or
owned-process settlement is unknown. #90/PR #93 now enforces the bounded cancellation path's exact
runtime/cancellation fence and group witness, preserving `cancel_uncertain` on missing evidence and
recovering durable settlement without replay. This does not establish a general normal-completion
settlement gate or escaped-descendant containment. The broader #56/#59/#60 requirements retain those
distinctions. This is not
a hostile-worker sandbox or a strict no-native-effect-after-expiry guarantee. [Accepted ADR 0011](docs/adr/0011-task-level-authority-and-trusted-development.md)
defines the authoritative baseline for this profile; its [approved Kernel issue-body patches](docs/architecture/ac4-issue-description-proposals.md)
record the corresponding acceptance alignment. The native app-server
requires provider auth in `HOME`, and the repository does not prove the terminal child cannot read it.
Ordinary local Codex is an explicit same-principal trust choice: use a limited provider account and
keep production/remote-write credentials out of the task user's account. This is not credential
isolation. Tasks requiring provider-key secrecy or enforced shell egress control are not supported by
the current path unless the selected profile proves those boundaries; ordinary local coding is not
blanket-refused.
The original wall deadline is persisted together with a Linux `CLOCK_BOOTTIME` projection, original
wall/boot anchors and verified host boot identity. Same-boot recovery reuses that projection; it does
not calculate a fresh allowance. Suspend consumes the original envelope. Expiry, observed clock
rollback, reboot, unavailable clock proof and legacy records without the original projection refuse
new authority. Clock qualification does not strengthen the native-effect isolation boundary above.

The separately opt-in [ADR 0008 verification-only profile](docs/adr/0008-linux-bubblewrap-verification.md)
uses native Linux bubblewrap and libseccomp for untrusted test children, including such execution
for review. A trusted controller supplies exact subjects/recipes/resources and current authorization;
candidate JSON or prompt text cannot select mounts or native policy. It is not activated by `task run`,
ordinary preparation, a profile migration or Codex workspace-write. Trusted-development remains
non-isolated; worker/harness and cold-reviewer model context isolation remain deferred.

The separate `run_live_reference` Python composition has a 1-100 observation budget, original
deadline recovery and a cancellation Operation. Its bounded exit does not prove remote descendants
have stopped. Those reference guarantees do not apply automatically to `task run`.

Runtime requests carry requested identity only. Acceptance requires matching runtime-resolved
identity evidence, retained durably for the exact operation/accepted handle. A receipt-only Codex
restart cannot reconstruct that resolution from a native thread read: without previously stored
resolution evidence it reports `identity_unavailable` and cannot accept a candidate. Unknown
generated-turn attestation remains distinct from verified configuration resolution. The live reference's
cancellation journal separates uncertain interrupt delivery from terminal observation; the task
composition now retains its own bounded cancellation Operation/receipt/group witness in status/export,
not generic native session recovery. Task acceptance currently satisfies a frozen
deterministic policy (`reviewer_required=False`), **not independent product review**. The durable
product review/remediation machinery is integrated through [#54](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/54)
and PR #92 using synthetic-first exact-subject receipts; native ordinary composition remains separate;
repository `/finish-pr` and `/loop` are development workflow, not its implementation or budget.

### Configured Work Budgets

`core.work_budget.WorkBudgetPolicy` specifies finite category counts, active-work capacity and retained
streaming bytes. `SQLiteProgramStore.bind_work_budget` binds explicit project and task policies to the
original envelope. One SQLite owner is the project capacity authority: different databases are not
silently aggregated into a global project quota. Attempt preparation and its outbox reservation commit
atomically; review and publication reserve alongside their intents. Recovery retains reservations,
counts and unknown work. Successful acceptance releases its logical work slot in the same transaction;
STOP/expiry still requires the bounded cancellation path's exact witness, not a lease or turn status.
The separate local work/resource handler below extends this with workspace/session fencing; the
ordinary SDK composes these boundaries; the independently configured drivers are described below.

New delivery rechecks the original Attempt, applicable specification, WorkUnit state, immutable
Operation binding and current observed resource headroom. Historical reservation/receipt replay is
not fresh dispatch authority. Source-qualified receipt identities retain their original
Attempt/Operation attribution across the whole capacity authority, including corrections.

An unresolved verification command result or owned-group settlement is `cancel_uncertain`, not a
failed check. Recovery checks this before restoring/resetting/cleaning the candidate workspace. A
retained original `OwnedVerificationCommand` can retire its live `Popen` group and journal an exact
operation/fence/opaque-group witness; no PID is restored from disk. Without that owner or qualified
durable settlement, conflicting reuse remains blocked. A lost result is never fabricated: physical
retirement permits only the existing exact runtime cancellation path, not ordinary acceptance or
rejection. This adds no daemon or stronger native isolation claim.

Successful command reuse also requires its original bounded workspace-integrity receipt, bound to
the exact command result and candidate head. Recovery uses the recorded tracked/untracked outcome,
not the clean workspace produced by restoration. Missing integrity proof stays uncertain before any
reset/clean; an incomplete bounded integrity capture cannot become a pass.

Ordinary `OwnerPolicy` can carry `work_budget`, `project_budget` and `project_id`. Approval binds those
policies without dispatching or reporting usage. Authorized meaning amendments keep the original
envelope and accumulated usage; old policies and Program bytes are not rewritten. Legacy preparation
remains readable, but a missing budget/clock binding cannot authorize new application dispatch.

`record_usage` retains source-qualified receipts and explicit correction chains for unitful money,
tokens, quota pools, compute, elapsed time and attention. Status/export separates reservations from
observations, known subtotals from unknown/unreported work, currencies, units and provenance. No prices,
routes or quotas are reconstructed. Resource ceilings are stop-on-observed limits; missing/in-flight
observations prevent further headroom claims. Installed external-client profiles do not prove a hard
inference cap: `strict_inference=True` is refused, not fulfilled by a synthetic receipt or a future
Router endpoint. Basic external-client work may retain unknown inference usage without a strict claim.
An estimate or partial numeric receipt is not complete resource coverage, including after physical
settlement. No installed producer supplies the final conservative bound needed to release that
unknown headroom; further resource-constrained admissions refuse rather than infer zero hidden work.

Work-budget clock authority was introduced in SQLite schema 4; work/resource ownership extends it in
schema 5 without changing original budget records. Its bounded per-Program clock row commits a pending-read
marker before acquiring a clock sample and commits guard floors before the capacity/outbox transaction.
Admission rollback cannot erase observed high-water evidence, and caches contain committed floors
only. A failed clock flush leaves durable uncertainty: the same live owner may flush its exact captured
sample, but a fresh process cannot invent that sample from its recovery wall clock. Historical reads
and cancellation journaling remain available; new authority refuses while evidence is incomplete.
Application decision-time callbacks consume the same durably observed store reading, not a separate
boot-clock sample. A fresh task validates its initial boot proof and projection before creating its
neutral store; failed initial proof leaves no task state to poison a corrected invocation. Existing
stores and recorded expiries are never silently adopted or refreshed.

Opening an existing schema-1/2/3 store first publishes a verified online backup named
`<database>.pre-schema-4-<logical-digest>`, then atomically installs the clock-state compatibility
boundary without rewriting historical records or the original schema-3 contract marker. Backup failure prevents migration;
transaction interruption retains the original schema and published recovery image. After commit,
reopen retains schema 4 rather than replaying effects. Actual installed readers from public base
`e2348656238a2ff9a3244868e2beb543d86f15a5` and schema-3 revision
`23a28e31c17018acb9900efeed2da1b9b03330cf` refuse schema 4 before claims/effects. Schema-2/3/4
bundles retain their own versioned manifests and complete artifact inventory; restore is
to a new offline path using the current reader, not downgrade permission or a live migration command.

The finite live reference also routes authority/capacity refusal inside observation or collection
through its durable STOP journal and bounded original-owned-group cleanup, even after a terminal
turn receipt. Terminality alone does not prove group settlement. Missing, failed or mismatched
settlement evidence remains `cancel_uncertain`; accepted receipts cannot publish after refusal.
An interrupt claim never proves that retirement ran: reentry may perform one bounded retirement of
the matching retained original owner without replaying an uncertain interrupt. Non-found restoration
enters the same durable STOP path before observing a handle; replacement groups are never adopted.
STOP also validates and reconciles a durable runtime receipt published before its accepted-reference
observation, independently of permission for new work. Missing, stale or mismatched receipts remain
explicit uncertain cleanup targets; receipt recovery never accepts a candidate or replays execution.

`task export` is a thin persisted task/Allocation/candidate/acceptance/PR summary, not the richer
reference export or a task-integrated `core.outcomes` pipeline. It lacks full requested/resolved/observed
identity, provenance, usage, review/remediation and cancellation history. A stored PR receipt is
historical evidence, not current remote state. The separate private outcome SDK below reads the
owner's existing store rather than upgrading the `task export` contract. Current task status/export
open SQLite themselves and are not concurrent views of an active exclusive controller. The served
snapshot/events/command/notification contract is separate from both exports.

## Ordinary Forgejo SDK

The trusted host composes `ports.ordinary.OrdinaryProgram` and `OrdinaryWorkClient` with independently
configured Forgejo discovery/dependency, intake, source, verification and product-review producers.
The same durable Program, Attempt, claim and budget path serves cooperative pull and retained managed
Codex handoff. The SDK exposes owner approval, worker request/start/report, exact candidate review and
separately authorized Forgejo synchronization; native ticket state is not Kernel acceptance. This is
not a remote API, a replacement coding agent or an automatic owner-approval mechanism.

The host must supply an authenticated owner, delegated worker, finite original budget and deadline,
trusted verification recipes, and a review profile with no inherited implementation context. Kilo
review uses a fresh native session and validates the only prompt and returned receipt. Tests run actual
installed handlers against synthetic Forgejo services; an optional pinned Kilo binary can exercise the
real local session protocol with a deterministic local provider. These checks are not a live provider,
billing, hostile-isolation or remote-deployment guarantee. Incomplete discovery, stale evidence, missing
settlement, unsupported native conditional effects and unknown synchronization outcomes refuse rather
than being interpreted as success.

The original approved source is materialized only after the shared resource claim. Exact controller
preparation has its own immutable schema-6 evidence; interrupted preparation and unrecognized workspace
bytes remain retained and require reconciliation. SQLite schema 7 fences older readers from qualified
proposal authority; prior schemas are backed up before migration. Schema-5 and schema-6 readers refuse
the newer schema before issuing work.
`make package-check` exercises installed pull, managed and mixed two-obligation Programs, reopen,
remediation, STOP and a lost Forgejo response without a duplicate send. The narrower `task run` command
below remains limited to frozen TaskSpecs and is not the ordinary SDK.

`OrdinaryProgram.observe_qualified_dependencies` can also read an inert version-1 qualified dependency
cut using an independently supplied work driver. The cut preserves native bytes, edge identities and
types, exact qualified subjects, provenance and the distinction between a complete native enumeration
and a finite visible-scope obligation. Every visible edge must be explicitly classified. This observer
and `recheck_qualified_dependencies` do not themselves authenticate an obligation or authorize execution.
An existing Forgejo-based Program proposal may include cuts as additional owner-reviewed context in a
version-2 proposal. Version-3 proposals can additionally select qualified work as ordinary WorkUnits,
with required native edges resolved only to exact selected qualified subjects and revisions. The
independently configured SCM ref, trusted baseline and relevance observations, declarations and cuts
enter the owner-reviewed scope and are rechecked by the ordinary path. The bounded
`JenkinsQualifiedBaseline` reader requires a host-configured exact build-to-recipe profile; Jenkins
success alone does not establish that mapping. Its content-addressed proof exposes that profile,
the exact build and SCM commit, and the retained native observation to the owner-reviewed proposal.
Historical qualified baseline records without that proof remain decodable but cannot authorize new work.
`GitHubJiraLiteralReadiness` requires owner-supplied
exact literal criteria, Jira open-status IDs, and an explicit repository-visibility attestation. It
uses the separately version-qualified GitHub REST `2026-03-10` all-open pull-request listing and
checks each exact head against the criteria. It refuses missing objects, differing base commits,
incomplete or moving scans, unknown state and unsupported versions. Two stable bounded scans are not
an atomic remote snapshot, and literal equality is not general semantic equivalence. These producers
do not execute repository recipes or replace owner approval. Recheck retains original freshness bounds
and earlier matching legacy or qualified receipt ages. Jira visible
links remain incomplete; a decision reference alone does not make them complete or prove owner approval.
An optional Jenkins CI check binds owner-reviewed build slots to each exact candidate commit; CI success
is one verification input, not task acceptance. Provider synchronization remains a separately authorized
`DriverApplication` operation, not an automatic consequence of acceptance. Legacy Forgejo draft and
version-1 proposal bytes are unchanged. The heterogeneous test uses these shipped producers against
synthetic provider services and host policy; it does not establish live product readiness.

Trusted hosts can alternatively compose `LiteralReadiness`, `ConfiguredQualifiedBaseline` and
`QualifiedCIProfile` with independently selected work, SCM, CI and context implementations. The host
supplies the version-qualified native open-work predicate, a complete bounded change inventory scoped
to the exact SCM binding, exact context subjects, and the native CI result/age/assurance interpreter.
These are trusted policy inputs, never callbacks selected by issue or worker content. The common
ordinary approval, claims, candidate checks, review/remediation, acceptance and recovery handlers are
unchanged. Candidate CI must match its approved binding and interpretation profile; no generic green
status, branch name or local result is promoted to external attestation. An empty optional context
selection is retained as empty, without substituting Confluence or fetching another source. Required
context must instead be explicitly selected and received. Historical Jira/GitHub and Jenkins producers
retain their original proof formats. Synthetic role substitution proves this composition seam, not
native support for additional providers; reusable native roles and the final installed combination
matrix remain separate deliveries.

For candidate CI, `prepare_qualified(ci_profile=...)` explicitly selects a reusable approved
configuration instead of the historical `ci_subjects` list of per-Attempt build slots. The selections
are mutually exclusive. This opt-in writes qualified draft version 2; version-1 drafts retain their
original bytes and slot semantics, and older readers reject version 2 rather than broadening approval.
Actions profiles expose their exact `reusable_selection`; approval requires no future native run ID.
Each candidate still receives fresh exact-commit native observations through the same ordinary
verification path. A durable version-2 receipt binds configuration, native execution identity,
WorkUnit/Attempt and candidate, and cannot be reassigned to another Attempt. Duplicate reads retain
their original observation/freshness interval; native results predating the approved source cut refuse.
GitHub run/attempt identities and Forgejo v16 run/per-job attempt identities remain distinct. Forgejo
requires a separate native run per Kernel Attempt; rerunning jobs within the same run cannot provide a
new attribution, even when a required job was rerun. This conservative limitation prevents unrelated
job reruns from disguising reused required results. This
read-only capability does not dispatch or rerun Actions, attest the actual native worktree, supply
Forgejo structured steps, or complete the separate #60 acceptance matrix.

Forgejo role evidence reuses the existing facade and scoped HTTPS transport. Work Management now
retains native dependency direction and cross-repository subjects through `ForgejoDiscovery`;
permission-limited, moving, truncated and unsupported observations remain incomplete. `ForgejoSCM`
reads full immutable commit IDs, bounded open-change inventories and native reviews. Review scans
require native total-count metadata: Forgejo filters pending reviews after pagination, so an empty
visible page does not establish exhaustion. Missing/hidden records refuse completeness; native
`stale`, `dismissed`, `official`, state and reviewed commit remain separate evidence, never Kernel
acceptance. The transport's original two-value `request` contract and all legacy effect paths remain
unchanged; its optional header-bearing read makes pagination evidence available without another client.

`ForgejoStatusVerification` binds explicitly trusted recipe/context mappings to existing exact-commit
status collections and plugs into `QualifiedCIProfile`/`ConfiguredQualifiedBaseline`. Its portable
build key is a configured selection, not a native build ID. It refuses missing/duplicate required
contexts, pending/unknown results, mismatched subjects and configuration drift. Native status evidence
is not Forgejo Actions run attestation or trusted local execution. Its observation age is retrieval
age, not a manufactured build timestamp. This observation-time profile compares exact repeated native
evidence and retains the earliest retrieval age, even across second boundaries; the default native
build-timestamp profile still requires identical result times. Timestamp semantics are bound in the
approved proof, and original age/nonrenewal and both observations' freshness remain enforced.
Cross-provider CI source binding requires an explicit
`TrustedSCMRemote` mapping; matching branch names, project names or bare SHAs alone do not configure it.
Work, source and CI roles may still use different instances and authorities.
`ForgejoCI.run` separately retains native Actions run metadata for the exact recorded commit and
repository. At the v13 compatibility pin, actual checkout, completed run jobs, job attempts and
required-step results are unavailable through these native APIs. Run metadata therefore remains
explicitly incomplete for qualified verification, even when its aggregate native status is success;
it cannot satisfy a stronger mandatory Actions capability or the final #60 positive matrix by itself.

These read contracts were checked against Forgejo `v13.0.1`, commit
`714b88f8b2947125ef829329744ce0a3cce48690` ([commit converter](https://codeberg.org/forgejo/forgejo/src/commit/714b88f8b2947125ef829329744ce0a3cce48690/services/convert/git_commit.go),
[native reviews](https://codeberg.org/forgejo/forgejo/src/commit/714b88f8b2947125ef829329744ce0a3cce48690/routers/api/v1/repo/pull_review.go),
[dependencies](https://codeberg.org/forgejo/forgejo/src/commit/714b88f8b2947125ef829329744ce0a3cce48690/routers/api/v1/repo/issue_dependency.go),
[Actions metadata](https://codeberg.org/forgejo/forgejo/src/commit/714b88f8b2947125ef829329744ce0a3cce48690/routers/api/v1/repo/action.go)).
That commit API reports `commit.tree.sha` as a commit ID; this implementation does not assert a tree
object from that field. This is source-verified compatibility plus synthetic offline conformance,
not live-server version/permission attestation or final #60 matrix acceptance. Native conditional
work/review/CI mutations not exposed by these roles remain unavailable; legacy conditional Git/AGit
effects continue only through their existing authorization path.

## Tracker-Free Artifact Programs

[#141's approved scope](https://forgejo.creatidy.com/Creatidy/creatidy-kernel/issues/141#issuecomment-24088)
extends the same Ordinary SDK to explicitly owner-selected non-code work. Use
`OrdinaryProgram.propose_artifacts` with an `ArtifactPlan`: finite named stages, exact source
subjects, predecessor inputs, named outputs and the per-stage owner gate. Bind the configured
artifact workspace, trusted check producers, optional cold reviewer, and the original finite
owner policy before approval. No tracker, Git, PR or CI is needed for this profile. It supports
cooperative pull only; managed push, repository synchronization and artifact publication or
production are not part of this profile. The engineering profile still requires its original checks.

The local adapter reads externally finalized, single-link, non-writable regular objects at
`sha256/<digest>` under a configured authorized root. It verifies size, SHA-256, access and object
identity, refuses symlinks, aliases and replacement, and returns the same verified bytes to the
trusted consumer. The bound is 32 named objects and 64 MiB total per candidate. The manifest
checks every named member; it does not treat an opaque archive as a verified member list. The
descriptor-only owned workspace and Kernel store retain small manifests, receipts and provenance,
not copies of the payloads. This is not a storage service: an external custodian controls production,
finalization, permissions, retention, and identity continuity. A local digest and read check do not
prove future availability or physical immutability against a privileged custodian. Use an owner-controlled
local mount and disjoint workspace; this is not hostile-worker, mount or credential isolation.

Local custody requires an explicit `digest_prefixes` tuple of lowercase SHA-256 prefixes; `("",)`
explicitly scopes approval to the entire configured root. The adapter requires both a matching
prefix and current host permission, then verifies the descriptor and bytes independently. Configure
the tuple as the maximum approved scope, not as a replacement for the live access check. Changing
that scope requires a new approval; earlier unscoped profiles are historical evidence only.

Read required source data and predecessor bytes via `OrdinaryWorkClient.read_artifact_input`, not by
dereferencing a mutable alias. This profile supports the existing `LocalDocumentKnowledge` v1 file
snapshot contract: the pinned digest must match the currently authorized live path. Producers that
can return a historical revision without proving it is still applicable are not supported here.
Applicable Knowledge reads finish before final predecessor custody checks for preparation, start and
byte delivery. This is not an atomic cut across producers. A candidate must submit exact descriptor metadata and an
authenticated cooperative settlement receipt. Normal workspace attribution/reconciliation still applies.
After trusted verification and any required independent review, a gated stage remains pending until
`decide_artifact` receives an authenticated owner decision bound to the pending-record digest and the
current Program revision. Exact command replay is historical. A rejection permits only separately
budgeted remediation under the original scope, after settled resources are released. Changes to method,
source or policy need fresh Program approval; changing the original work envelope is not a retry.
Unavailable custody or context blocks further authority for the affected work, not the historical record.
An already-dispatched review can reconcile its original receipt independently of current artifact
availability. An exact recovered `REQUEST_CHANGES` records rejection and findings without reading the
rejected payload; acceptance and successor inputs still require live custody. The artifact execution profile
binds the approved producer set. Older profile references remain historical, not authority for new work.
Receipt recovery does not resend the review or accept an unavailable result. An authoritative
absence report closes the original review without approval, allowing owner release of already-settled resources
and bounded, explicitly linked remediation; an unknown review still blocks both. An unavailable custody
directory does not prove exact object loss. A dispatched check with no retained result is not rerun;
the local callback cannot recover a lost reply. Without an exact trusted settlement witness, conflicting
resources remain fenced. A witness can settle an effect but cannot supply passing evidence. An expired lease is
not settlement; hidden inference or owner attention is not reported as zero. After an amendment,
`recover(decision_id, reconcile_only=True)` can reopen the original artifact approval for its existing review
receipt. It does not restore authorization to submit, dispatch or accept under that approval.
For cold receipt recovery during a custody or Knowledge outage, the trusted host can retain the original
`root_identity` and, for custody, `namespace_identity` and pass them back at composition. The pins reconstruct
the original binding. All live reads still verify actual identities, and receipt-only recovery does not accept work.

SQLite schema 8 fences earlier readers before authority. Existing history, Git verification,
proposal and acceptance encodings are unchanged. Upgrade publishes a verified backup before its
schema transaction; a backup preserves local evidence, not externally custodied bytes. The shipped
installed-package tests cover synthetic offline reception and do not claim live interoperability.

## Local Owner-Served State

For a running trusted-local controller, construct `OwnerProjection` with its existing
`SQLiteProgramStore` on the store-owning thread. The local version-1 client is
`creatidy-kernel-client`: it reads `snapshot` or `events`, or uses a separately host-bound worker or
owner capability for the documented ordinary commands. It never opens the active SQLite file.

The host supplies a preconnected local descriptor, for example by creating a `socket.socketpair()`,
binding the owner endpoint with `LocalWorkerSession.attach()`, passing the peer with
`subprocess.Popen(..., pass_fds=(peer.fileno(),))`, calling `serve_once()` on the owner thread when
the endpoint is readable, and then calling `detach()`. Owner and observer capabilities are distinct;
the wire request cannot choose a principal, provider policy, review verdict or outbox fence. The CLI
accepts only an already-passed `--fd`, not a network URL. See the [version-1 local contract](docs/architecture/contracts.md#local-owner-served-contract)
for commands, expected revisions, gap handling and limitations.

Progress is bounded, producer-scoped and lossy. A `gap` requires a new snapshot; it is not a durable
global event log. Historical command receipts do not renew authority. Closing a client descriptor
does not cancel an Attempt or prove physical settlement. The trusted host must authenticate and bind
callers before passing a descriptor; this is not a remote authentication or hostile same-UID isolation
scheme, and no remote listener is enabled by this contract.

For a separately running backend launched by the trusted supervisor, the Linux-only
`adapters.served_host.launch_owner` and `receive_owner` SDKs provide a version-checked inherited
owner descriptor with supervisor-configured producer and recipient labels. Those labels are not durable or
cryptographic identity. The supervisor still binds the exact existing owner session and services it on the
SQLite owner thread. This is not attachment to an already-running backend, peer authentication or
hostile same-UID isolation; see the [supervisor contract](docs/architecture/contracts.md#supervisor-launched-owner-backend).

## Private Outcome SDK

On the SQLite owner thread, `ports.outcome_export.export_private_outcome` reads a versioned local-only
Program outcome using the explicit `private-metadata-v1` owner policy. The installed
`adapters.outcome_file.write_private_outcome` can publish that result as a new 0600 file in a
previously opened owner-private directory descriptor; it never replaces an existing name. It is an SDK,
not a new CLI or remote service. The default ephemeral HMAC key links references within one export;
an owner may separately retain and explicitly supply a 32-byte key for cross-export correlation.

Raw identifiers, source content, prompts, workspace paths and free-form findings are excluded; unknown
source rights are not treated as sharing permission. Resource subtotals remain separated by source,
unit and provenance
where the private policy permits their labels, while omitted labels and missing costs remain explicit.
This is not complete billing, current remote state, approval to share, or evidence of causal model
quality. The [private outcome contract](docs/architecture/contracts.md#private-outcome-export) defines
publication uncertainty and producer-coverage limits.

## Ordinary Preparation

Ordinary issues use the installed Python API `creatidy_kernel.ports.intake.OrdinaryIntake`,
not `task run`, a new CLI approval flag, or a remote approval endpoint. Preparation takes one
controller-selected `IssueSubject` (HTTPS origin, repository, issue number, branch and exact base)
and untrusted `Declaration` bytes. It returns a versioned inert `Draft`, including evidence-backed
relevance and explicit unknowns. An ordinary draft is not an approved `ProgramSpec`.

The trusted local controller composes `ForgeIntakeEvidence` with a read-only `ForgejoForge`,
its exact `ForgeBinding`, `GitContentSource` over vetted controller-owned Git objects, an identified
`BaselineReader`, explicit `ContentCriterion` values, a clock, and a finite `max_pages` scan bound.
No recipe, hook, test, inference, worker or Forge effect runs during preparation. Baseline evidence
must already exist and bind the exact selected source and recipe. Empty checks and unknown baselines
are not passes. The built-in positive relevance producer supports literal exact-file-content
obligations only, not general semantic correctness. General criteria yield an unresolved-equivalence
draft; missing objects, unsupported forks, partial/moving scans and permission failures remain distinct.

`prepare(task_id, selected, declaration, expected_parent=...)` appends immutable amendments when
meaning or evidence changes. Reobserving unchanged content returns the existing revision. `history`
recovers those original bytes. `approve(principal, draft, policy, decision_id=..., expires_at=...)`
requires a current owner `Principal` supplied **outside** proposer/Console data, an explicit trusted
`OwnerPolicy` (including budget, authority, scopes, recipes, producer identities and freshness), and
fresh current evidence. It persists the exact decision and consumption and creates/amends a domain
Program that remains **DRAFT**, without an Attempt or worker grant. Unknown required meaning/evidence,
expired decisions, stale revisions, issue edits, changed baseline and unapproved scope changes refuse.
A failing baseline is admissible only for its exact explicitly approved repair reference.

Host authentication is the existing trusted-caller assumption in `ports.authority`, not authentication
by a label or JSON field. The controller must authenticate callers and protect policy, store and
reader composition before supplying a `Principal`. Workers and Console must never be given this
trusted controller access. No same-UID hostile isolation or new authenticated channel is claimed.

`handoff(principal, approved, policy, ScarcityRouterAllocator)` revalidates current authority and
delivers every original declaration field/byte, evidence subject, revision and decision to the real
Router translator. Explicit typed markers received under #51/Router #175 return an inert
`ResourceRequest` retaining the full handoff; unsupported textual meaning returns
`ordinary_requirement_mapping_unavailable` with safe field-specific `problems`. Neither result performs
transport or enables ordinary execution. The historical exact-encoding/private-local fixture still
refuses intact, without reference/L0 fallback or changes to frozen #143/#166.

The trusted controller's `adapters.scarcity_router.requirement_markers(owner_requirement,
interface=owner_binding)` generates the single quality marker and optional interface marker for
review **inside the original Declaration bytes before approval**. It does not choose/calibrate a
profile or infer numerical minima from prose. The format follows Router
`5c48d51f1eb1f11424a5100eb2ccf20a6cba4581` (D-075): complete `TaskRequirement` in
`scarcity-router.requirement.v1:`, optional existing `profile_id`, and existing `RequestBinding` in
`scarcity-router.request.v1:`. Nonempty textual `context` and `unknowns` refuse. Result criteria,
recipes, path/network/effect requests and provenance stay bound to Kernel's original approval,
not converted into Router permission.

Only explicit `intake.select(principal, approved, policy, configured_allocator)` requests a model
recommendation, rechecking current approval after transport before returning it. Configure exact
`runtime_bindings` and independent `RuntimeSupport` facts (runtime/version/evidence, supported
structural features, output allowance); Router cannot create harness support. Optional profiles
require an independently configured `profile_policy_version`, the complete approved expanded floor,
and exact returned profile/version/requirement equality. There is no local profile catalogue or
floor lookup. Selection is not reservation, gateway admission, privacy enforcement, a worker grant
or ordinary dispatch. The reference application refuses to allocate new ordinary work via its L0
path. #52 was retired wontfix without an accepted route consumer; #53/PR #85 is closed not implemented and supplies no accepted
native reception or strict-expiry proof.

`make package-check` exercises preparation, approval, intact refusal, typed recommendation over
synthetic loopback HTTP and exact evidence reopen in an isolated installed wheel with synthetic
Forgejo-shaped reads and real local Git objects. It also exercises offline
host-qualified source acquisition, an owned use lease and the shared exact local admission gate.
The preparation fixture is also runnable as
`uv run --locked python tools/check_prepared.py <existing-empty-native-directory>`; it creates only
synthetic local state, not a real task or live approval. See [contract reception](docs/architecture/contracts.md#local-intake-reception)
for the strict local declaration format and [migration](docs/architecture/migration.md#ordinary-record-compatibility).

## Local Work Ownership

`ports.ownership.WorkOwnership` is the installed trusted in-process application entrance for #59.
The host binds the authenticated `Principal`, exact owned workspace, session/effect scopes, interaction
mode and supported profile when constructing it. Requests cannot supply a Principal or elevate a worker
to owner. This is not remote authentication or a new CLI/API server. The normal SQLite owner handles
interleaved clients and Programs; a second process cannot open that owner's active database.

`claim` commits exact Program/WorkUnit/Attempt preparation, Operation intent, existing work-budget
reservation, claimant and increasing resource generation together. Identical command/input returns the
historical claim, not renewed authority; changed input or claimant conflicts. Historical lookup compares
only the explicit revision/Attempt/claimant/mode/profile/resources/lease request before any new capture
or live-capability check. The first selected workspace baseline remains immutable observation, not a
caller input: edits, expiry, revocation, quarantine, reopen or exact physical retirement do not prevent
reading the same recorded result and never make it a renewed grant. `renew`, observations,
candidate handoff and delivery fences retain the original durably verified wall/boot horizon. Source
cache acquisition leases remain read-only object-copy leases, not mutation claims. Expiry, revocation
and missed heartbeats never release conflicting workspace/session/effect resources. Nonconflicting
work remains independently admissible within its configured project/work capacity.

These physical workspace fences also apply to common store preparation, known-Attempt reservations and
delivery, including generic/unowned typed callers in other Programs. WorkUnit identity stays
Program-local; canonical absolute workspace scopes conflict globally, including ancestor/descendant
paths. Noncanonical absolute paths and symlink aliases refuse rather than normalize, and opaque legacy workspace keys are
not reinterpreted as filesystem paths. Existing generic physical work without applicable exact
settlement cannot be silently adopted by a new claim or competing generic work; domain terminal state
alone is not physical settlement. Late delivery rechecks the currently retained owner/generation.

Physical-path and ownership-artifact validation/staging run outside business SQL before a fresh,
independently durable original wall/boot-clock cut. Decision-local facts and staged content digests are
then consumed by pure SQL admission guards; no filesystem validation callback runs after that cut.
Changed preflight paths or reentrant store changes refuse, while clock floors and committed owner
cancellations survive failure. Unreferenced staged blobs may remain after rejection, but their references,
claim, budget and Operation still publish atomically; retained capacity is checked before staging and at
publication. This relies on the existing cooperative reservation protocol and controller custody of the
path namespace during an owner decision, not hostile same-UID filesystem isolation or physical preemption.

Logical completion and resource settlement are different facts. `SatisfyWorkUnit` and
`record_work_completion` may settle logical capacity but never prove workspace/session quiescence.
For a canonical physical subject, fresh `SatisfyWorkUnit` requires qualified runtime and every real
effect to be settled even without an ownership claim. `FinishAttempt` may remain a logical terminal
report so verification can run; neither that report nor a historical accepted fact authorizes a new
publication. Fresh publication intent and delivery require the same proof, excluding only the actual
current publication operation, never arbitrary other effects. Existing accepted history remains readable
and replayable without being upgraded into physical or new publication authority.

Owned publication authorization commits a typed `ownership-publication` receipt with its AUX
reservation, Operation and dispatch binding. It records the original owner, exact claim/generation,
accepted candidate and immutable effect/request identity. Exact retries look up that receipt before
capture, profile or clock checks and return the Operation's current status only as history, including
after release/retirement or a lost reply. They never renew delivery authority or ignore other pending
effects. Changed identity/input refuses; an old untyped AUX intent is not invented into original owner
approval. Fresh authorization and every delivery retain the current proof/subject/clock gates.

Fully qualified closed generic history is filtered before filesystem probing or conflict search.
A changed old pathname therefore cannot block confirmed independent work. An explicit current target
is still preflighted and validated even when its previous work was closed: aliases refuse rather than
normalize, while live/unqualified effects continue to retain their applicable resource holds.
The trusted-profile `record_work_settlement` entry records separate typed qualification bound to the
original reservation, Attempt digest, workspace, Operation request and delivery fence; producer code
supplies the original fence when available. It is not a worker boolean or an evidence-string heuristic.
Owned claims continue to require their exact cooperative/managed `HandoffProof`, and other real effects
require applicable qualified settlement. Historical untyped rows stay readable but unqualified; an
applicable producer can reconcile them without rewriting their original evidence. New typed records
cause the actual older schema-5 readers to refuse rather than silently erase this distinction.

Retry and remediation reservations consume finite count budgets, not separate physical-effect slots.
They need no invented termination receipt and are never refunded by resource release. Interrupted
`BudgetedChecks` recovery uses the same physical preflight and fresh independently durable clock cut
before reserving a retry; unknown tool/publication effects remain held separately.

The explicit `kernel:cooperative-task-scope:v1` pull profile supports authenticated `quiesce` receipts.
They cover only the claimed task resources, not the user's Kilo process/server, physical model identity
or managed cancellation. Managed work can use `CodexOwnedSessionWitness` over the original retained
`CodexStdio` owner and its version-qualified `codex:owned-session:<version>` group profile. Start and
normal/STOP settlement must match that exact owner, profile, Attempt, generation and resource set.
No PID is adopted or shared session signalled. Cold/missing evidence is unknown; observed escaped scope
is durably quarantined. This retains ADR 0011's same-principal/native-termination residual, not strict
syscall expiry, escaped-descendant containment or the verification-only sandbox's stronger guarantees.

`adapters.owned_workspace.LocalOwnedWorkspace` creates a new leaf under a private controller-owned
parent, retaining its ownership records outside the worker leaf. Its durable capacity-authority binding
prevents a separate database from adopting that tree. Descriptor/no-follow bounded captures include
tracked, untracked, out-of-scope, verification and symlink entries without following symlinks or running
Git/hooks. Multiply linked files are refused without reading their bytes. Captures share the original
work/project retained-byte capacity and retain original bytes as immutable artifacts; any changed subject is unattributed
until an authenticated owner explicitly reconciles the exact retained subject. There is no reset,
stash, auto-adoption or rebase. The default capture bound is 16 MiB/10,000 entries; the trusted host can
configure the byte bound, and oversized/unstable captures refuse rather than omit files.
Store-side fresh-subject rechecks use the smaller original task/project retained-byte ceiling as a
conservative finite raw-read bound, not as recovery of an unstored adapter `max_bytes` setting.
The app's explicit capture limit and encoded-artifact retention, deduplication and remaining-capacity
checks remain separate and unchanged; rechecking an already retained subject needs no new byte allocation.

`submit`, `candidate_subject`, protected publication intent and `dispatch` check current generation,
original authority, exact candidate and applicable task/effect settlement. Verification/acceptance
producers use the fresh `candidate_subject` guard; submission is not verification or acceptance.
Ordinary consumers must use these handlers rather than claim an owned outbox entry directly. Owner-only
`release` preserves settled workspace bytes for explicitly reconciled reuse with a new generation.
`cleanup` can retire only an exact empty owned leaf after settlement/effect reconciliation. It first
moves the leaf into protected controller custody, checks the moved inode, and uses nonrecursive rmdir:
racing writes or replaced identities are retained. Nonempty workspaces, artifacts and unknown user data
are never recursively deleted. A durable exact post-rmdir witness permits retry after a failed SQLite
release commit; missing witnesses or interrupted retirement remain uncertain, never inferred from
pathname absence. Do not remove markers or recreate directories to force recovery.

Ownership records use schema 5. Existing schema-1/2/3/4 databases receive a verified original online
backup named `<database>.pre-schema-5-<logical-digest>` before the atomic authority-boundary migration;
old history, IDs, unknowns, clock rows and artifacts are not rewritten. Older schema-4 readers refuse
before they could ignore resource claims. Restoring to a new SQLite identity does not silently rebind
an old physical workspace. `make package-check` exercises actual installed pull and managed handlers,
synthetic dedicated native processes and actual pinned schema-2/3/4 reader refusal outside the checkout.
The ordinary SDK adds its separately versioned schema-6 controller-preparation boundary; it does not
enable #57 remote transport, live inference or unapproved Forge effects.

## Independent Project Drivers

`core.drivers` supplies a separate `kernel-driver-subject:v1` opaque external identity codec;
`ports.drivers.ProjectDrivers` composes independent Work Management, SCM, CI and Knowledge bindings.
Jira keys are not Kernel Task IDs or universal integers. Provider family, implementation major,
API version, HTTPS instance including port, tenant, project/namespace, native kind/key/revision
and rights/provenance remain attributed. A Jira updated string is not a Git commit. Unknown
revisions and permission-limited 404s are unavailable evidence, not absence or acceptance.
Legacy `IssueSubject`, `Reference`, frozen tasks and Forgejo/AGit bytes are unchanged.

Executable adapters in `adapters.project_drivers` use the same bounded, no-redirect stdlib HTTPS
transport in production and tests. The supported first composition is Jira Cloud v3 selected
issue/native directed links + GitHub REST `2026-03-10` repository/ref/commit/PR/native reviews +
Jenkins numbered Git-plugin builds + Confluence Cloud v2 pinned page storage content. An independent
`RepositoryDocumentation` reader reads bounded exact UTF-8 Git blobs through the retained local
source interface; it does not need Confluence or substitute for inaccessible Confluence content.
`adapters.forgejo_drivers` exposes version-1 family views and the unchanged native effect facade.

Additional independently selectable read roles reuse the same ports and ordinary lifecycle:

- `GitHubIssues` (`github-issues`, REST `2026-03-10`) reads exact issues and repeated bounded native
  `blocked_by` lists, preserving numeric IDs, node IDs, directions and cross-repository targets.
  Native page exhaustion proves only caller-visible scope, not hidden-edge absence. A fresh exact
  owner `EdgeObligation` remains required; issue prose, summary counts and native Closed grant nothing.
- `GitHubActionsCI` (`github-actions`, REST `2026-03-10`) binds the full source commit, repository ID,
  native run ID, explicit native run attempt and complete bounded attempt-specific jobs. Missing
  attempt identity, skipped/missing required jobs or steps, inaccessible pages, ambiguous executions,
  forks, changed observations and mismatched source/workflow bytes refuse qualified verification.
- `ForgejoActionsCI` (`forgejo-actions`, declared `16.0.0` compatibility) binds native run/job IDs and
  each job's own attempt, handle and task ID. It never invents a shared run-attempt number. Native
  aggregate success with a skipped required job is not sufficient. Forgejo has no structured native
  step-result API at this pin: a profile requiring that capability refuses before reads, rather than
  parsing log text into an attestation. These are source-verified compatibility profiles, not a live
  server-version or permission attestation and not an assumed `>=16` compatibility range.

`ActionsRecipe` is trusted, finite workflow/recipe selection: exact workflow path/content SHA-256,
native workflow ID, full push ref, required job-name labels and optional required native step names,
plus explicit decision/visibility references. Labels never replace retained native job identities;
duplicate labels refuse, and Forgejo's unavailable native workflow-job key remains unavailable.
Both Actions roles verify exact-commit workflow blob bytes and bind the profile in the existing
`QualifiedCIProfile`/`ConfiguredQualifiedBaseline`. Forgejo push payload/ref/repository/commit must
agree; successful exact-commit directory listings establish `.forgejo`, `.gitea`, `.github` workflow
directory precedence instead of guessing from the filename. Separate CI/source repositories or
authorities require explicit `TrustedSCMRemote`, checked against native CI repository identity.
Only push/top-level workflow profiles are supported here; pull-request and reusable-workflow provenance
are not inferred. Native rerun attempts are read under their exact provider identities; dispatch,
rerun and cancel effects are not supplied. Native execution records and selected step statuses are
not an independent observation of the actual worktree, immutable external-action resolution,
hostile-worker isolation, billing or universal gate coverage. Required stronger unavailable evidence
cannot be replaced by a green aggregate or another role.

`TrustedLocalVerification` (`trusted-local`, `owned-command-v1`) is a selectable existing
`CheckProducer`, not an external CI run. It reads genuine finalized `OrdinaryGitWorkspace` command
receipts with exact core subject, configured recipe/policy and explicit `TRUSTED_DEVELOPMENT` profile.
It preserves the original Evidence producer, artifact identity and age, performs no execution,
creates no new receipt/grant, and does not upgrade local results into a sandbox or provider attestation.
The existing application still owns command dispatch, budget/fence/group settlement and acceptance.
An explicit exact-source/recipe mapping can project an already recorded genuine local result into the
existing `QualifiedBaseline` port, without inventing a provider run identity or rerunning code.
Historical receipt reads also work after reconstructing the workspace SDK object, without restoring
an execution claim; they remain historical evidence, never new execution or acceptance authority.

`LocalDocumentKnowledge` (`local-documents`, `file-snapshot-v1`) reads only an explicitly selected
native root and authorized relative keys, with finite byte/path limits, no-follow directory/file
descriptors and closing source/permission checks. Snapshot revisions are actual `sha256:` content
digests, not fabricated provider versions. Symlinks, hardlinks, special files, replacement, disappearance,
revocation and source/configuration drift remain unavailable; no Confluence/network fallback or document
management service is introduced. Its binding's HTTPS origin identifies the trusted owner instance,
not a fetched URL. `RepositoryDocumentation` retains immutable Git-blob semantics and additionally
refuses changed source configuration; working-tree removal alone does not withdraw an immutable blob.

Native contract provenance: GitHub OpenAPI `2026-03-10`,
[`c9c95fe34ced05fe076001f5c55704742bc8e7f8`](https://raw.githubusercontent.com/github/rest-api-description/c9c95fe34ced05fe076001f5c55704742bc8e7f8/descriptions/api.github.com/api.github.com.2026-03-10.json),
and Forgejo v16.0.0
[`07ba27a02b8db81be78e336f8597a355c04adb18`](https://codeberg.org/forgejo/forgejo/src/commit/07ba27a02b8db81be78e336f8597a355c04adb18/routers/api/v1/repo/action.go)
([native wire types](https://codeberg.org/forgejo/forgejo/src/commit/07ba27a02b8db81be78e336f8597a355c04adb18/modules/structs/action.go),
[push workflow selection](https://codeberg.org/forgejo/forgejo/src/commit/07ba27a02b8db81be78e336f8597a355c04adb18/services/actions/notifier_helper.go)).
These factual API inspections and synthetic installed-package conformance do not establish live
interoperability, product GO or the final integrated #60 matrix.

Bindings are explicit trusted-host configuration, not discovered from task URLs. Construct each
`DriverBinding` or use `binding_from_mapping` with exactly `family`, `implementation`, `version`,
`origin`, `tenant`, `namespace`, `api_version`, `rights`. Unknown fields/majors refuse. For example:

```python
scm_binding = binding_from_mapping(
    {
        "family": "scm",
        "implementation": "github",
        "version": "1",
        "origin": "https://api.github.com",
        "tenant": "approved-organization",
        "namespace": "approved-organization/approved-repository",
        "api_version": "2026-03-10",
        "rights": "owner-policy:repository-data-v1",
    }
)
http = DriverHTTP(
    scm_binding,
    "/repos/approved-organization/approved-repository",
    read_authorization=host_read_authorization_header,
    headers={"X-GitHub-Api-Version": "2026-03-10", "Accept": "application/vnd.github+json"},
)
scm = GitHubSCM(http, host_clock, writer_login="approved-native-account")
```

The example names are trusted-host callbacks/imports, not a new CLI or environment/profile loader.
Read callbacks return the native complete Authorization header, such as OAuth `Bearer ...` or an
approved native Basic header. Public reads may omit them. A read-only configuration needs no write
callback or mutation token. Enable a separate host-held write callback only for an authorized effect;
neither credentials nor their discovery paths are serialized in bindings, Task input or Operations.
Jira and Confluence origins are configured independently even when using the same vendor. Jenkins
also requires a trusted-host `TrustedSCMRemote` mapping of the exact Git URL to the complete SCM
binding and a host-supplied mapping-evidence reference. This explicit attestation is not independent
proof of repository identity; do not derive it from a worker, Jenkins response or matching SHA.
The fact retains the mapping digest. Different URLs are not implicitly equivalent.

`DriverApplication.synchronize` is a trusted host entrance for already accepted work, not the #106
planner/engine. It uses the original authenticated `WorkOwnership` owner, exact accepted candidate,
immutable intent, original work budget/deadline, outbox claim, fence, receipt and reconciliation.
The potentially blocking host `authorize(claim, mutation)` runs once before dispatch and returns an
ephemeral `DriverEffectGrant` or `None`, not a Boolean. The immutable grant binds that exact claim/effect,
a positive policy revision, absolute expiry and a host-owned standard-library `threading.Event`.
Revoke/replacement permanently sets the old Event; never clear it or share the grant with workers.
After all reads, credential resolution and workspace captures, the existing durable authority/outbox
cut returns its exact captured decision time. Only grant expiry against that time and the nonblocking
Event flag are checked before the HTTP opener; no authorizer, clock callback or local preflight runs
after the cut. Kernel authority, body pins, original deadlines and delivery fences still independently
apply. Grants are never persisted or accepted from worker input. Workers must not receive drivers,
credentials, this application object or authorizer callbacks.
Confluence current-page replacement additionally requires `authorize_draft`, a separate trusted-host
callback that returns an ephemeral `DriverDraftGrant` bound to the exact claim, mutation and
`OperationKey`, including request digest. It explicitly permits Confluence's native reconciliation
to alter or overwrite an unpublished draft, including a concurrent draft. Its independent expiry and
invalidation Event are checked at the same final durable cut; absence or mismatch refuses the send.
Never clear or reuse an invalidated Event. Cached receipts remain historical and do not renew either grant.
Supported native effects are explicit-commit GitHub **COMMENT review append** and server-version-
conditional Confluence current-page replacement. They are not merge permission. GitHub PR creation/
PATCH and Jira conditional edits/transitions refuse because their supported REST interfaces do not
provide the required expected-head/updated CAS. Forgejo AGit remains Forgejo-specific.

Repeated complete visible review scans are not serializable snapshots. Jira visible links always
need a trusted owner-approved exact `EdgeObligation` with freshness before use as readiness evidence;
missing/filtered links never become an empty dependency graph, and native Closed never becomes Kernel
acceptance. No planner derives edges or authority from prose. Unknown/lost mutation replies are not
automatically retried: marker + native identity/actor/content/revision may reconcile a receipt; absence
and eventual indexing do not prove nonexecution. Partial SCM/knowledge synchronization remains separate
visible Operation outcomes, with no saga, compensation or exactly-once claim. Kernel acceptance is
independent of external synchronization success.

`make package-check` runs `tools/check_drivers.py` from outside the checkout against the installed
package: real HTTP request/response paths at synthetic local services, mixed bindings, owner-approved
edge evidence, exact Git documentation, accepted-work publication, lost reply/reopen reconciliation,
partial synchronization and retained Forgejo reads/AGit facade. It makes **no live account, credential,
provider, inference or deployment claim**. The named **live provider/profile reception gate** still needs
owner-authorized account/rights, service/plugin-version and real receipt evidence for each deployment.
Endpoint/permission/version/terms evidence and native refusals are in
[contracts](docs/architecture/contracts.md#independent-provider-contracts);
[migration](docs/architecture/migration.md#independent-driver-migration) forbids automatic ID/scope/trust mapping.

## Public Operator Surface

The installed `creatidy-kernel` command is self-contained for the bounded-task operator path;
the former private operator wrapper is no longer required.

### Installation And Recovery

For a local source build, Python 3.12+, `uv` and the locked build dependencies are prerequisites.
`uv build --no-build-isolation` creates a local wheel and sdist; use `uv pip install --python
/absolute/path/to/venv/bin/python /absolute/path/to/the-built.whl` to install into an explicitly
selected environment. Dependency acquisition may require network access; no published package or
signed release is implied. Verify the actual artifact and [compatibility cut](docs/architecture/successor.md#installed-compatibility-cut-2026-11-04)
before an upgrade. `creatidy-kernel config template` and `config validate` are local configuration
tools. `doctor` and `task preflight` can acquire source and contact configured services; they are not
an offline-only check and neither authorizes execution.

Before upgrading, stop the controller and preserve a verified bundle using the installed
`SQLiteProgramStore.backup` SDK on a supported native filesystem. Opening an old store with the new
reader can migrate it: preserve a verified original backup before opening it with a new version. The
store also creates versioned pre-schema backups during applicable migrations. Restore a verified bundle
to a **new** offline path through `SQLiteProgramStore.restore_backup`; it requires a `BackupBundle`, an
existing parent, and absent destination database and artifact directory. See
[state recovery](docs/architecture/migration.md#installation-upgrade-and-cleanup) for the executable SDK
example. A newer schema or unsupported storage refuses; never remove SQLite sidecars, rewrite version
markers, replay unknown effects or use an older binary as a repair method. Preserve workspaces and
original profile/key material for explicit reconciliation.

Uninstalling the Python distribution, for example with `uv pip uninstall --python
/absolute/path/to/venv/bin/python creatidy-kernel`, does not delete local state, cache, profiles or keys.
There is no automatic recursive cleanup command. Delete state or cache only under the owner's explicit
authority, after the controller is stopped and recovery needs and unknown effects are resolved. Profiles,
SOPS keys and other owner data are separately owned; package removal never authorizes deleting them.

```sh
uv run --locked creatidy-kernel config template            # generic profile template with placeholders
uv run --locked creatidy-kernel config validate --profile ~/.config/creatidy-kernel/kernel.env
uv run --locked creatidy-kernel --profile ~/.config/creatidy-kernel/kernel.env doctor --task 166
uv run --locked creatidy-kernel --profile ~/.config/creatidy-kernel/kernel.env task preflight --task 166
```

`doctor` runs the same quota-free readiness composition as `task preflight` and renders safe,
closed-vocabulary diagnostics with fixed remediation hints. It never starts a native thread or
turn, never writes Forge state, and readiness is still not run approval. Blocked results carry a
typed `reason` plus an optional safe `category`: Router failures distinguish endpoint unreachable,
HTTP rejection, invalid response/schema, no eligible selection, and selection incompatible with the
controller runtime binding; source failures distinguish acquisition, fetch, remote-mismatch,
checkout, and exact-base problems. Response bodies and credentials are never echoed.

Normal operation requires no checkout-path, Codex, or state configuration:

- **Source.** Kernel acquires its own read-only controller cache from the TaskSpec canonical
  repository under `${XDG_CACHE_HOME:-~/.cache}/creatidy-kernel/source`, verifies the exact
  canonical origin before every new use, refreshes it with a bounded fetch, and fails closed if the
  refresh fails. The location is `source/v2/<sha256(canonical HTTPS origin)>/<owner>/<repository>`:
  hosts and non-default ports are distinct; explicit port 443 is equivalent to the default.
  There is no sibling-directory or workspace-layout search; a dirty cache is refused.
  Stable per-repository native `flock` files in `source/.locks-v2` coordinate processes and threads.
  An acquisition/object-copy lease has a finite contention window (`source_busy`), not a lock held
  throughout a healthy model session. Native Git children retain the same lease descriptor if the
  controller dies while they still use the source; model sessions do not inherit it.
  The JSON ownership marker binds canonical URL, root/location,
  checkout/Git-directory/lock inodes and UID, with its token matched to the controller metadata
  on the same locked inode; plain historical `1` markers are not proof.
  Unknown/corrupt/foreign entries and interrupted unique staging trees are retained, never deleted,
  replaced or adopted. Do not delete lock files or relabel unknown data to force readiness.
  Explicit source overrides are read-only; their local executable Git configuration, symlinked Git
  paths, alternate objects, linked worktrees and gitlinks/submodules are refused. Git's inert
  no-include config listing validates the actual grammar before operational commands. No source hooks,
  filters, fsmonitor or ambient credential helpers run. Source transport keeps TLS verification and
  refuses redirects. A local mirror is an explicit advanced transport, not a new source identity.
  See [source compatibility](docs/architecture/migration.md#source-cache-compatibility).
- **Codex.** `CREATIDY_KERNEL_CODEX_BIN`/`VERSION` are optional: Kernel deterministically resolves
  the explicit override or the first `codex` on `PATH`, probes `codex --version` in the closed
  operational environment, and validates the version shape and native schema with the existing
  inference-free mechanisms. A unusable resolved installation is reported by safe category and is
  never silently substituted with another installation.
- **State.** Task state defaults to `${XDG_STATE_HOME:-~/.local/state}/creatidy-kernel/task`;
  the SQLite storage-safety requirements are unchanged, and `--data-dir` remains the explicit
  override.

Source leases cover local validation and copying exact objects into controller-owned bare storage
with no hardlinks, then validate that snapshot before new thread/turn starts, including after
blocking allocation/authorization callbacks. Explicit source owners must not move or modify their
checkout during the copy cut; Kernel writes no lease/lockfiles there. The Path-returning acquisition
API is an unleased compatibility handle; Python consumers use `source_use` through their own copy.
Only supported native local Linux filesystems are accepted, using the existing storage topology
gate. This is cooperative trusted-local-controller ownership, not hostile same-UID isolation, a
multi-task controller proof, NFS support or an upgrade of the separate verification-only sandbox.

Profiles are generic dotenv files of the same neutral runtime contract (literal `KEY=VALUE`
values, never shell input). `--profile` values override the process environment for that
invocation; `--sops` additionally decrypts a user-supplied SOPS-encrypted profile with the
user's own SOPS key environment through the `sops` executable. This is not a secrets manager:
there is no key generation, storage, or recipient configuration, no committed secrets, and no
deployment-specific constants in the public product. Profile values are never printed, logged,
or serialized into evidence; diagnostics report key names only.

## Optional Recommendations

`creatidy_kernel.adapters.scarcity_router.ScarcityRouterAllocator` implements only public
`POST /v1/select` (machine-interface v1 with D-057 explicit effort). Configure a bare Router
origin and exact supported Runtime bindings; an optional bearer credential travels only in the
request header. Non-loopback traffic requires verified HTTPS, and redirects are refused. The
echoed-credential check is deliberately conservative: use an opaque secret, not a public model
name, effort label or short common string that may also occur in legitimate decision text. A
response containing the configured credential is refused, never persisted as provenance. The
adapter maps the bounded reference capability/context request to public hard requirements;
unsupported capability identifiers fail explicitly. It never ranks alternatives or falls back to
FixedAllocator. A valid selection is independently checked against the configured Runtime's exact
provider/model/effort support and capability/context limits.

New Attempts preserve provider, model, opaque variant, explicit effort, rationale and canonical
public decision provenance. `null` effort remains unconfigured; `"none"` remains an actual effort.
Missing effort, incompatible versions/configurations, no eligible candidate, malformed responses,
authentication and network failures raise `AllocationUnavailable`. No source/account/access mode,
quota reservation or guaranteed future capacity is inferred. The transport's source revision,
reuse decision and modifications are recorded in [the reuse record](docs/architecture/reuse.md)
and [NOTICE](NOTICE); the Router package is not a runtime dependency.

Ordinary model pins and supported tool/context/reasoning requirements tighten only existing
`TaskRequirement` fields. Streaming/structured-output and harness feature demands are independently
checked and retained separately, never invented as `/v1/select` wire fields. Executable resource pins,
client profile aliases, explicit output ceilings, unsupported access/channel fields, vision and privacy
demands refuse before transport. `null` optional minima mean no additional demand, not unknown
adequacy; false booleans are not denials or grants. The selected exact model/variant/effort must still
match controller facts. Safe categories distinguish unsupported/invalid requirements, no eligible
selection, incompatible harness, unreachable endpoint, HTTP rejection and malformed response.
Ordinary Allocation version 2 additionally retains the complete approved draft/revision/evidence,
decision bytes, Program digest, actual sent request, interface and independent compatibility facts.
Legacy/version-1 Allocation bytes stay unchanged and readable; old L0 decisions are never relabelled.

Preparation atomically binds recoverable allocation/context bytes with the immutable Attempt and
operation intent, before dispatch. Restart uses those original bytes and reconstructs missing
artifact publications without calling the allocator. An outage or changed Router recommendation
cannot change an existing Attempt; a new Attempt is a separate allocation boundary. Corrupt or
missing durable evidence fails closed rather than triggering re-routing.

The Codex composition receives per-Attempt inputs from that durable Allocation. Explicit effort
requires a controller-configured `supported_efforts` set of `(provider, model, effort)` tuples,
evidenced against the pinned native runtime version, not inferred from the recommendation.
Codex receives explicit thread configuration and turn effort, verifies its thread configuration
receipt, and retains resolved evidence separately from unknown generated-turn attestation.
The native handle and its configuration snapshot are published together before the runtime
receipt is accepted. Recovery replays that durable snapshot if a process stops before receipt
acceptance or before the separate identity artifact is published. Known later observations must
not contradict the original resolution, including when Allocation effort was unconfigured.
`run_reference(..., allocator=...)` supports offline substitution; `run_live_reference` accepts
exactly one `allocation` or `allocator`. Native-shaped tests prove the two-WorkUnit flow without
paid inference; the CLI remains fixed/offline by default. Program acceptance and the separate AGit
Forge effect are unchanged, and neither path can merge or deploy.

## Architecture Decisions

| Contract | Document |
| --- | --- |
| Components, authority map, vocabulary and invariants | [Unified work target](docs/architecture/target.md) |
| Existing mechanisms and reuse choices, including upstream limitations | [Reference catalogue](docs/architecture/reuse.md) |
| Adapter conformance, effect recovery and merge races | [Port contracts](docs/architecture/contracts.md) |
| Trust boundaries and malicious-worker assumptions | [Threat model](docs/architecture/threat-model.md) |
| Existing Creatidy mapping, without wholesale migration | [Migration analysis](docs/architecture/migration.md) |
| Current G01-G13 coverage, registered work and historical A-F corpus | [Coverage roadmap](docs/architecture/successor.md) |
| Independent challenge and remaining risks | [A0 review](docs/architecture/a0-review.md) |
| Canonical CI, mirror and deferred release activation | [Delivery contract](docs/architecture/delivery.md) |

| ADR | Decision |
| --- | --- |
| [0001](docs/adr/0001-product-and-ownership.md) | Mission, local ownership, public/private topology and Forgejo authority |
| [0002](docs/adr/0002-stack-and-package.md) | Python, one typed package and inward dependencies |
| [0003](docs/adr/0003-durability-and-effects.md) | SQLite history, atomic outbox and external reconciliation |
| [0004](docs/adr/0004-ports-and-resources.md) | Runtime, resource, workspace and forge boundaries |
| [0005](docs/adr/0005-authority-and-acceptance.md) | Capabilities, independent verification and genuine Human Gates |
| [0006](docs/adr/0006-context-and-outcomes.md) | Bounded context and user-owned outcome history |
| [0007](docs/adr/0007-shared-harness-routing-observability.md) | Shared product/harness/routing/state ownership and explicit proof gaps |
| [0011](docs/adr/0011-task-level-authority-and-trusted-development.md) | Accepted trusted-development authority, STOP and deadline/recovery baseline |
| [0012](docs/adr/0012-unified-work-coordination-and-drivers.md) | Integrated unified pull/push core and independent drivers; implementation remains separate |

Contributions: [CONTRIBUTING.md](CONTRIBUTING.md). Security: [SECURITY.md](SECURITY.md).
Licensed under [Apache-2.0](LICENSE). Adapted-source attribution is distributed in [NOTICE](NOTICE).
