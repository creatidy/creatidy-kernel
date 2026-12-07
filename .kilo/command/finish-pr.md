---
description: Finish an existing PR through bounded native review and in-scope remediation
---

<!-- Adapted from Model Intelligence for Kernel identity, A0 and validation; see NOTICE. -->

Finish the owner-selected Forgejo PR: $ARGUMENTS

Operate in the primary implementation context. Read AGENTS.md and its rules.
Its "Independent Review — Conversational Independence" policy governs reviewer sessions.
This invocation authorizes only the selected PR's linked issue scope and normal
remediation commits/pushes; no additional issue, replacement PR or merge.
An explicit owner `/loop` may reuse this procedure in its sole primary context;
selection/merge/closure authority lives only in loop.md, never in `/finish-pr`.

Delivery budget: by default at most 10 whole-PR review invocations per issue delivery,
INCLUDING the initial review, COMMENT, invalidated reviews and corrected retries.
Use a higher ceiling only under the [review ceiling rule](../rules/10-task-system.md#review-ceiling).
Before the first review verify `.task_progress.md` is Git-locally excluded, then
append a delivery ledger keyed by issue/PR (and `/loop` invocation ID if applicable).
Before EVERY reviewer dispatch verify the next ordinal is within the applicable ceiling,
then reserve/persist it with frozen SHAs and pending result. Record returned verdict,
remediation commits and checks.
Reinvoking `/finish-pr`, changing phase, reviewer task, model or session MUST reuse
the same delivery counter, not initialize zero. If prior dispatch/count recovery
is ambiguous or unavailable, BLOCKED. Do not erase history or reset a stopped
delivery; STOP_REVISE still requires an explicit owner decision, not a new PR/name.

1. Fetch actual PR metadata and linked issue via `forgejo-mcp`. Require an open,
   unmerged canonical Creatidy/creatidy-kernel PR targeting `develop`. Verify
   canonical remote, fetch current base/head and inspect status/branches. Use the
   normal checkout when safe; for an owner-authorized concurrent task, use one
   isolated temporary worktree rather than disturb the active checkout. Safely switch
   to the existing PR branch, or create its local
   tracking branch at the fetched PR HEAD if absent. Never create a replacement
   branch. Never stash/reset or overwrite others' work. Diagnose dirty/diverged state;
   use a clean authorized worktree when that resolves ordinary checkout contention.
   It is not an owner decision unless resolving it requires an owner-controlled action.
2. Require the current PR branch to be clean and match MCP HEAD. Freeze exact
   HEAD, base and merge base before either remediation or review. A clean but
   ahead local branch is not the canonical PR HEAD; do not patch or push from it.
   After these checks and ledger reconciliation, if the ledger has an outstanding
   current non-APPROVE, resume at step 4 with that original result and ordinal,
   not at a new review. This includes a verified owner restart under the review
   ceiling rule. If such a restart requires changes before the next review but
   the retained review is now historical, resume at step 5 with the retained findings
   only as evidence for the explicitly required changes, not as a current verdict
   or assessment. Revalidate those findings against the current subject and edit
   only if the applicable ceiling has room for a fresh review. After remediation,
   return through step 2 for fresh exact-subject CI and review.
   Before any review, verify canonical CI has successfully run required
   `make check` and `make package-check` and audit on the exact delivery subject,
   including actual checkout and required step evidence, per validation.md. Missing,
   pending, stale, failed or ambiguous CI is not success. Inspect reviewer permissions. The
   reviewer verifies canonical repository/PR/ref commit metadata through read-only
   Forgejo MCP and checks those exact commits against this primary-prepared clean
   local checkout. It does not need anonymous Git transport. Review frozen objects/
   current clean branch in this same checkout by default; a separate environment
   requires concrete technical necessity under AGENTS.md. The parent must not edit/switch
   branches while the reviewer is active.
3. Before either native or alternate reviewer dispatch, verify and record that
   any owner-imposed pre-review condition is met on the frozen subject. Do not
   dispatch if this cannot be verified. Check the applicable ceiling and persist
   the next ordinal before dispatching either path, including retries.
   Spawn a fresh foreground native `task` with `subagent_type: pr-reviewer`,
   `background: false`, no `task_id`. Supply only PR URL/number, exact expected
   HEAD/base and whole-PR review instructions with this checkout path.
   Do not supply past findings, implementation reasoning or a requested outcome.
   The agent owns the result contract/model. Parse its JSON and require the exact
   frozen SHAs, valid field types/verdict and verdict semantics from `pr-reviewer`.
   Record the original result under the reserved ordinal before acting on it.
   A missing native task/agent is a review-infrastructure failure: diagnose it and
   try an authorized independent read-only reviewer path with the same exact-HEAD
   contract, only through the same pre-dispatch checks and reservation above.
   Never self-review, lower the contract, or use an unapproved service.
4. Revalidate the frozen subject: read the actual local branch and HEAD and
   require a clean checkout on the selected PR branch at the frozen HEAD.
   Re-fetch canonical PR metadata and `develop`; require the same open/unmerged
   Kernel PR targeting `develop` with the same head ref, HEAD and base.
   Validate a recovered review against the same result contract as a fresh review.
   APPROVE with empty findings, matching current HEAD/base SHAs, clean checkout,
   successful required validation and still open/unmerged develop target yields
   READY_TO_MERGE / APPROVE. Never merge.
   A valid current `APPROVE` never dispatches the architect. Changed subject or
   missing, malformed or infrastructure-only review results go to technical
   recovery in step 8, not to the architect. An infrastructure failure consumes
   its ordinal but is not a finding.

   For a valid current `REQUEST_CHANGES` or `COMMENT`, get architecture advice
   before choosing a response. Recover a usable assessment for the exact original
   result, or dispatch a fresh foreground native `task` with
   `subagent_type: review-architect` in the same frozen checkout. First identify every finding and every material
   judgment or finding in COMMENT limitations, retaining their original indices;
   distinguish technical limitations from concerns without dropping mixed results.
   Give the architect the original review JSON and ordinal, indexed concerns,
   reviewer mandate, accepted issue and criteria, PR and exact HEAD/base/merge base,
   relevant frozen diff excerpts, and Kernel source, contract and ADR references.
   Supply pointers, not the desired answer. Record the pending attempt in the existing
   ledger before dispatch so reentry cannot reset the retry allowance. Do not edit
   or switch while it runs.

   After return and before reusing a saved assessment, repeat the actual local
   branch, HEAD and clean status check and the canonical PR and ref checks at the
   start of step 4. A clean checkout at another HEAD or branch is stale, even if the
   architect echoed the right SHAs. On mismatch, do not use the assessment; follow the
   stale-subject recovery in step 8 without overwriting concurrent changes.
   Validate fields, exact ordinal/SHAs/verdict, and allowed dispositions. Require
   exactly one assessment per required original reference and reject unexpected
   references. Accept an empty assessment list only when no concerns require one.
   `NEEDS_EVIDENCE` must name verified facts, the gap and a concrete authorized check.
   Reject technically blocked or incomplete assessments even when the JSON parses.
   Record advice and technical attempts in the existing excluded ledger beside the
   original result; bind reuse to the same issue, PR, ordinal, original result, frozen
   subject and accepted criteria. The architect does not consume a whole-PR review
   ordinal. Missing, invalid or incomplete advice is a class-A execution issue under
   the blocker rules in `10-task-system.md`: diagnose the failure and allow at most
   one materially changed authorized assessment retry on the same review, with the
   same currentness checks. Otherwise return BLOCKED. Do not substitute self-assessment
   or spend a fresh reviewer ordinal to bypass the gate.

   Verify cited evidence and resolve obtainable evidence gaps before acting. Advice
   is not a verdict or authorization. A verified genuine owner commitment follows
   class-B escalation with options and consequences before further editing.
   An out-of-mandate or immaterial concern does
   not justify a patch. An evidenced in-scope defect goes to step 5. Do not
   change accepted criteria or treat disagreement as approval. A current non-APPROVE
   without an actionable defect or owner decision follows step 8. This same gate
   applies when `/loop` invokes FINISH; standalone `/review-pr` is unchanged.
5. Evidence-backed in-scope defect from REQUEST_CHANGES or COMMENT (or an explicitly
   required historical restart change under step 2): check scope and authority.
   Genuine incompatible acceptance, architecture or material scope decisions
   yield OWNER_DECISION_NEEDED with concrete alternatives. Tool, environment, public-
   source access, dependency, filesystem and command failures are engineering blockers;
   try the smallest authorized changed-strategy remediation before escalation.
   Otherwise reproduce
   each actionable finding. Before patching check the remaining delivery budget;
   at the applicable ceiling return STOP_REVISE without patches that cannot receive a fresh review.
   Remediate all in scope and add regression tests.
   Classify each as direct incomplete remediation or genuinely new semantic/
   architectural defect; record that distinction and the reviewed HEAD/verdict.
6. Run focused validation; after push verify full `make check` and `make package-check`
   and audit in canonical exact-subject CI rather than duplicating them locally. Inspect status, intended diff,
   full base delta, whitespace and recent commit style. Verify configured and
   effective author/committer are Adrian Tkacz <adrian.tkacz@creatidy.com>.
   Stage only intended files, commit normally and push the SAME PR branch through
   canonical Git. Never amend, squash, force-push or rewrite published history.
   Recheck remote/MCP head and return to step 2 with a NEW reviewer task.
7. Never dispatch beyond the applicable review ceiling. At that bound an exact valid APPROVE may
   yield READY_TO_MERGE; genuine decisions yield OWNER_DECISION_NEEDED. An external
   dependency or exhausted authorized infrastructure alternatives yields BLOCKED,
   and remaining actionable findings yield STOP_REVISE;
   summarize recurring patterns,
   especially substantial new semantic/architectural defects in A0 proofs. Never
   reset the issue delivery's review count or patch indefinitely. The ceiling is
   not a target: stop as soon as an owner decision is clearly required.
8. Technical recovery and residual non-APPROVE: do not treat first-path failure as
   terminal. Re-freeze the current authorized subject after a stale review or
   assessment, preserving the ledger. For review infrastructure failure, change a
   relevant condition (review environment, sanitized inputs, pinned-source acquisition,
   smaller offline reproducer or authorized independent reviewer path). Attempt a
   bounded remediation with a changed relevant condition only when a fresh review is
   within the applicable ceiling, and reserve the next ordinal before dispatch.
   Do not repeat the same failed inputs/environment. A new session/model alone is
   not a changed condition. For a valid assessed non-APPROVE without an authorized
   patch, preserve the original verdict. Seek fresh independent review only after
   a material change to evidence or relevant review conditions and within the same
   ceiling. If no authorized route can establish approval, report BLOCKED with the
   exact remaining evidence/capability gap and paths tried; use OWNER_DECISION_NEEDED
   only when a genuine owner-controlled commitment remains.

Return one final report: issue/PR URLs, every reviewed HEAD/base/verdict,
review ordinals, remediation commits, final exact HEAD, validation/limitations and exactly one
terminal status READY_TO_MERGE, STOP_REVISE, OWNER_DECISION_NEEDED or BLOCKED.
Optional concise final issue/PR comments are reporting only; reviewer task results
are the handoff. Do not require owner relaying, Forgejo review publication,
external orchestration, release, deployment or main promotion.
When reused by `/loop`, READY_TO_MERGE is internal; map OWNER_DECISION_NEEDED to
STOP_AND_ASK and stop the entire invocation. Other blockers/bounds terminate the
loop too, never skip to another issue. Merge/completion remain loop.md's procedure.
