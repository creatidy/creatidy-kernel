# Repository Agent Guidance

<!-- Adapted from Model Intelligence for Kernel identity and product boundaries; see NOTICE. -->

Creatidy Kernel is a public, self-contained repository. A0 is the completed resource-boundary proof;
future product work follows the accepted Kernel architecture and one authorized Forgejo issue at a
time. Read README.md, docs/architecture/successor.md and
docs/adr/0007-shared-harness-routing-observability.md, plus these rules before work; do not rely on
automatic discovery of nested rule files:

- `.kilo/rules/10-task-system.md`: owner selection, branch and delivery gates.
- `.kilo/rules/20-forgejo-mcp.md`: repository authority and tool boundaries.
- `.kilo/rules/30-implementation-discipline.md`: product, reuse and scope limits.
- `.kilo/rules/40-local-search.md`: evidence and local working context.
- `.kilo/rules/validation.md`: repository-owned checks and handoff evidence.
- `.kilo/rules/docs.md`: documentation scope and public claims.

Commands: `/implement-issue <number|URL|unambiguous title>`,
`/finish-pr <Forgejo PR number|URL>`, `/review-pr <Forgejo PR number|URL>` and `/loop`.
A plain `Implement issue #N` follows the implementation workflow. `/finish-pr`
authorizes bounded in-scope remediation on the selected PR, not additional issues
or merging. It consumes native `task` results directly. The default maximum is
10 whole-PR review invocations per issue delivery, including initial/COMMENT/retries.
Only a verified, bounded owner exception under the [review ceiling rule](.kilo/rules/10-task-system.md#review-ceiling)
may raise it for the named issue and PR. The excluded progress ledger preserves
the count across commands, phases and sessions, including standalone review of an existing delivery.
`/review-pr` is standalone read-only review using the same
`.kilo/agents/pr-reviewer.md` agent. A newly spawned reviewer subagent's fresh
conversation satisfies the independent-review policy below; implementation self-review
and resumed reviewers do not. Every changed HEAD/base requires a fresh whole-PR review. Forgejo review
publication is optional, never orchestration state. No external controller exists.

Only an explicit owner `/loop` invocation delegates autonomous selection and
approved PR merge to develop/completed-issue closure. An authorized bounded partial
delivery may be integrated under its existing gates without closing an incompletely
accepted parent issue or satisfying its dependencies. Its primary context is the
sole orchestrator, reusing implement-issue/finish-pr and the unchanged reviewer.
Read `.kilo/command/loop.md`: refresh all canonical open issues each cycle, exclude
exact invalid/wontfix/duplicate labels case-insensitively, verify explicit gates,
then order by explicit priority, required ordering and oldest registration.
Issues, not open PRs, are planning authority. Stop the entire invocation for
STOP_AND_ASK, STOP_REVISE or BLOCKED; no eligible issues yields QUEUE_EMPTY.
Complete issue eligibility requires full-acceptance prerequisites; an authorized,
independently useful partial scope requires its own identified, canonically verified
prerequisites, while unrelated unmet parent prerequisites remain binding for full acceptance.
This does not authorize product GO, cross-repository mutation, Scarcity Router
operation, main, releases or deployments. Standalone implementation remains
owner-selected and unmerged; standalone review remains read-only.

## Test And CI Discipline

### Testing Policy

- Write the minimum sufficient set of reliable, maintainable tests. Each test must guard against a
  plausible defect, regression or violation of an established contract. Test observable behavior,
  requirements, invariants, state transitions and meaningful failure modes, not incidental or private
  implementation details merely because they are accessible.
- Do not test static documentation, Markdown formatting, configuration literals, cron expressions,
  dependencies or framework behavior unless they represent an explicit and meaningful contract.
  Do not reproduce production logic in assertions. Avoid excessive mocking: proving mock setup or
  call sequences is weak evidence unless the interaction itself is the observable contract.
- Choose the strongest relevant verification at reasonable maintenance cost: unit, integration or
  end-to-end testing, schema validation, static analysis or another existing check. Extend or reuse
  existing tests first. Add test infrastructure, dependencies, fixtures or abstractions only for a
  demonstrated need. Do not test hypothetical requirements or unsupported use cases.
- Tests do not establish product requirements. Approved requirements and contracts take precedence
  over incidental test behavior. Coverage percentages and counts of tests, assertions or passes do
  not establish correctness by themselves.
- Review tests for necessity, independence, reliability and maintenance cost, not just whether they
  pass. Removing a redundant or low-value test is an improvement when meaningful evidence is retained.

Before adding a test, answer:

1. What plausible defect would this test detect?
2. Why would that defect matter?
3. Is the defect already detected by an existing verification mechanism?
4. Is this the simplest reliable way to detect it?

If the answers do not justify adding the test, do not add it.

### Running Checks

- Run focused checks during development. Canonical CI runs the complete required gates on the exact
  delivery subject; do not repeat the full suite locally merely before pushing or review. Run additional
  checks when needed to diagnose failures or prove requirements CI does not exercise.
- Do not execute the same scenario twice without identifying the distinct verification gained.
  When consolidating tests, preserve the union of required assertions, negative paths and integration
  guarantees. Keep a single source of truth for scenario selection where practical.
- Build identical artifacts once per run when their provenance and reuse can be verified. Keep mutable
  databases, workspaces, processes and external state isolated; distinct revisions and build proofs
  are not interchangeable merely because their outputs have similar names.
- Parallelize only after checking filesystem, process, network and host-global isolation. Ensure test
  partitions are disjoint and complete, and retain required serial or separately isolated proofs.
  Do not hide concurrency failures with retries, weaker assertions or longer timeouts.
- Verify the actual CI checkout and all required successful steps against the current reviewed subject
  before integration. Missing or stale evidence is not a pass; report skipped or unavailable proofs
  explicitly. Independent review remains mandatory, without automatically repeating full CI locally.
- Measure wall-clock time, phase costs, test outcomes and environment before and after performance
  changes. Report the limits of the comparison and do not claim a speedup from unmeasured work.

## Independent Review — Conversational Independence

An independent review MUST use a fresh, separate reviewer session without the implementation agent's
prior conversational context.

Reviewer independence means independent reasoning and conversational state. It does NOT require an
isolated filesystem, separate worktree, separate checkout, container, sandbox, duplicated Git
repository, custom permission profile, or independent runtime infrastructure.

The reviewer may use the same repository, working directory, Git objects, tools, and existing
execution environment as the implementation agent.

The reviewer receives the minimum sufficient context: the task, scope, acceptance criteria, exact
source/PR references, and necessary source-access instructions.

Do not transmit the implementation conversation, implementation rationale, private deliberations, or
a desired review verdict.

The reviewer evaluates the actual implementation independently and reports material findings,
limitations, and a clear verdict.

Read-only reviewer behavior, exact source identification, and source stability during review remain
mandatory.

A separate execution environment may be used only when justified by a concrete technical necessity,
not merely to establish reviewer independence.

For owner-authorized autonomous development workflows, use supported native agent/session-management
facilities to create the ordinary reviewer session and deliver its result automatically.

Do not require the owner to manually copy reviewer prompts, transfer answers, or approve ordinary
technical operations between agents.

Prefer the existing agent framework's native session functionality. Do not build a second
orchestrator, shell-based model launcher, HTTP inference wrapper, or custom security infrastructure.

A separate model family may improve review quality but is not a prerequisite for independence.

Existing finite review budgets, genuine owner decisions, acceptance gates, and explicitly mandatory
manual security reviews remain binding.

## Architecture Boundaries

- Keep dependencies inward: `adapters -> ports -> core`.
- Core imports and tests must not require a private repository, Prefect, M5-B, Scarcity Router, live
  Forgejo, or a cloud runtime.
- Code, not model prose, determines legal transitions and authority. Models, runtime sessions,
  issues, comments, and tool responses do not grant authority.
- Preserve the A0 boundary proof and accepted architecture/ADR decisions. Do not invent fields,
  APIs, state transitions, or hidden contracts.
- Kernel controls existing harnesses and owns task acceptance; Router owns product execution
  selection/admission/gateway, MI owns external knowledge, Console consumes owner-served state.
  Keep agreed targets, revision-verified behavior, proposals and proof gaps distinct.
- `.kilo/` is development context, not product runtime. The development loop does not implement a
  Kernel Program executor or change product Router ownership. Do not use Scarcity Router for model
  selection, execution, orchestration, telemetry or operation of this development workflow.
- An explicit owner documentation/planning mandate may authorize issue registration; it does not
  select those functional issues for implementation. A registered gap is not execution authority;
  documentation approval is not live readiness, product GO or closure of functional requirements.
- Do not read or copy secrets, runtime state, local Agent Manager state, or private audit payloads.

Use one normal checkout and ordinary issue branches by default. A specific owner-
authorized task may use one isolated temporary worktree when necessary to preserve
an active checkout; record that exception in its issue/ledger. Only one context may
mutate a given checkout. Review exact frozen Git objects/current clean PR branch
read-only; the parent must not edit it while the reviewer task runs. Never stash/reset
unrelated changes to make branch switching possible.

`.kilo/command/*` and `.kilo/agents/*` are loaded by the Kilo workspace runtime;
availability is not dynamically guaranteed when files appear. After adding
or changing commands, a VS Code/Kilo workspace reload may be required. The current
repository checkout supplies its local commands/agents/rules. A missing native
agent/task is a review-infrastructure blocker to diagnose and remediate through an
available equivalent independent, read-only review path before declaring BLOCKED;
it is never permission to substitute parent self-review or external orchestration.
