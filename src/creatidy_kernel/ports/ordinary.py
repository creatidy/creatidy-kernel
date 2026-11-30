# SPDX-License-Identifier: Apache-2.0
"""One ordinary Program application; native transports and worker requests have no authority.

The trusted host binds its principals, source/check producer and handoff profile.
Pull and managed start share request/report, Core selection and the same immutable
Attempt/Operation. There is no hidden planner, alternate scheduler or model loop.
"""

import re
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import asdict, dataclass, replace
from typing import Protocol, cast

from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.domain import (
    ActivateProgram,
    AmendProgramSpec,
    AttemptSpec,
    FinishAttempt,
    InputBinding,
    Program,
    ProgramSpec,
    SpecAmendment,
    StartAttempt,
    WorkUnit,
)
from creatidy_kernel.core.drivers import DriverFact, DriverSubject, EdgeObligation, WorkObservation
from creatidy_kernel.core.execution import Candidate
from creatidy_kernel.core.external_artifacts import SHA256, TOKEN
from creatidy_kernel.core.intake import (
    Declaration,
    Draft,
    IntakeRefused,
    IssueSubject,
    OwnerPolicy,
    digest,
    encode,
    object_from,
)
from creatidy_kernel.core.ordinary import ArtifactPlan, DependencyEvidence, OrdinaryProposal
from creatidy_kernel.core.ordinary_qualified import (
    QualifiedBaseline,
    QualifiedDependencyCut,
    QualifiedDraft,
    QualifiedReadiness,
)
from creatidy_kernel.core.ownership import HandoffMode, WorkClaim
from creatidy_kernel.core.verification import (
    CandidateResult,
    ProductReviewRequest,
    RejectedResult,
    VerificationPolicy,
    exact_subject,
)
from creatidy_kernel.ports.application import (
    BudgetedChecks,
    Collection,
    ExternalCollection,
    OwnerCandidateDecision,
    OwnerCandidateStore,
    manifest_bytes,
    receive_candidate,
    reject_pending_candidate,
    remediation_context,
)
from creatidy_kernel.ports.drivers import Knowledge, SourceManagement, WorkManagement
from creatidy_kernel.ports.intake import IntakeStore, OrdinaryIntake, draft_from
from creatidy_kernel.ports.ownership import OwnershipStore, WorkOwnership
from creatidy_kernel.ports.program_store import OperationRecord
from creatidy_kernel.ports.verification import (
    ProductReviewDispatcher,
    ProductReviewStatus,
    ReviewProducerBinding,
    dispatch_product_review,
    product_review_operation_id,
)


class OrdinaryStore(IntakeStore, OwnershipStore, OwnerCandidateStore, Protocol):
    def work_budget_status(self, program_id: str) -> dict[str, object]: ...
    def report_revision_guard(self, program_id: str, revision: int) -> AbstractContextManager[None]: ...
    def work_decision_time(self, program_id: str) -> int: ...
    def check_work_authority(self, program_id: str) -> None: ...
    def find_operation(self, operation_id: str) -> OperationRecord | None: ...
    def revoke_work_budget(self, program_id: str, evidence: str, *, expected_revision: int | None = None) -> None: ...
    def stop_ordinary_program(
        self, program_id: str, command_key: str, actor: str, evidence: str, *, expected_revision: int | None = None
    ) -> Program: ...
    def accept_ordinary_preparation(
        self, claim: WorkClaim, owner: str, subject: str, *, expected_revision: int | None = None
    ) -> None: ...
    def find_ordinary_preparation(self, claim: WorkClaim) -> bool: ...


class DependencyReader(Protocol):
    def read_dependencies(self, subject: IssueSubject) -> DependencyEvidence: ...


class QualifiedBaselineReader(Protocol):
    def read_baseline(self, source: DriverSubject, recipe_digest: str) -> QualifiedBaseline | None: ...


class QualifiedReadinessReader(Protocol):
    def read_readiness(
        self, cut: QualifiedDependencyCut, source: DriverSubject, declaration: Declaration
    ) -> QualifiedReadiness | None: ...


class OrdinaryWorkspace(Protocol):
    @property
    def authority_deadline(self) -> int: ...
    @property
    def reference(self) -> str: ...
    def initialize(self, attempt: AttemptSpec, check_current: Callable[[], None]) -> str: ...
    def restore(self, attempt: AttemptSpec) -> None: ...
    def collect(self, attempt: AttemptSpec, claim: WorkClaim) -> tuple[Candidate, Collection | ExternalCollection]: ...


class ArtifactWorkspace(OrdinaryWorkspace, Protocol):
    @property
    def artifact_binding(self) -> str: ...
    def read_artifact_input(self, attempt: AttemptSpec, name: str) -> bytes: ...
    def retained_candidate(self, attempt: AttemptSpec, claim: WorkClaim) -> tuple[Candidate, str] | None: ...
    def retained_output_lost(self, attempt: AttemptSpec, claim: WorkClaim) -> bool: ...
    def validate_submission(self, attempt: AttemptSpec, snapshot: bytes) -> None: ...
    def recheck_collection(self, attempt: AttemptSpec, collection: ExternalCollection) -> None: ...


class OrdinaryReviewer(ProductReviewDispatcher, Protocol):
    @property
    def authority_deadline(self) -> int | None: ...


@dataclass(frozen=True, slots=True)
class OrdinaryApproval:
    proposal: OrdinaryProposal
    policy_digest: str
    decision_id: str
    expires_at: int
    program: Program


@dataclass(frozen=True, slots=True)
class OrdinaryHandoff:
    attempt: AttemptSpec
    claim: WorkClaim


def proposal_from(raw: bytes) -> OrdinaryProposal:
    """Decode original producer bytes without rereading peers or granting authority."""
    value = object_from(raw)
    fields = {"version", "kind", "program", "objective", "drafts", "dependencies"}
    version = value.get("version")
    if version == 2:
        fields |= {"qualified_cuts"}
    elif version == 3:
        fields |= {"qualified_cuts", "qualified_drafts"}
    elif version == 4:
        fields |= {"artifact_plan"}
    if (
        type(version) is not int
        or version not in (1, 2, 3, 4)
        or set(value) != fields
        or value.get("kind") != "ordinary-program-proposal"
        or any(
            type(value.get(name, [])) is not list
            for name in ("drafts", "dependencies", "qualified_cuts", "qualified_drafts")
        )
    ):
        raise IntakeRefused("unsupported historical ordinary proposal")
    try:
        drafts = tuple(draft_from(encode(item)) for item in cast(list[object], value["drafts"]))
        edges: list[DependencyEvidence] = []
        for draft, item in zip(drafts, cast(list[dict[str, object]], value["dependencies"]), strict=True):
            if item["subject"] != draft.evidence.subject.payload():
                raise IntakeRefused("historical native dependency subject differs")
            edges.append(
                DependencyEvidence(
                    draft.evidence.subject,
                    tuple((edge[0], edge[1], edge[2]) for edge in cast(list[tuple[str, str, int]], item["required"])),
                    cast(str, item["reference"]),
                    cast(int, item["observed_at"]),
                    cast(int, item["fresh_until"]),
                    cast(bool, item["complete"]),
                )
            )
        proposal = OrdinaryProposal(
            cast(str, value["program"]),
            cast(str, value["objective"]),
            drafts,
            tuple(edges),
            tuple(
                QualifiedDependencyCut.parse(encode(item))
                for item in cast(list[object], value.get("qualified_cuts", []))
            ),
            tuple(QualifiedDraft.parse(encode(item)) for item in cast(list[object], value.get("qualified_drafts", []))),
            None if version != 4 else ArtifactPlan.parse(value["artifact_plan"]),
        )
        if encode(proposal.payload) != raw:
            raise IntakeRefused("noncanonical historical ordinary proposal")
        return proposal
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise IntakeRefused("malformed historical ordinary proposal") from error


class OrdinaryProgram:
    def __init__(
        self,
        store: OrdinaryStore,
        intake: OrdinaryIntake | None,
        dependencies: DependencyReader | None,
        owner: Principal,
        policy: OwnerPolicy,
        verification: VerificationPolicy,
        clock: Callable[[], int],
        *,
        execution_profile: bytes,
        qualified_work: tuple[WorkManagement, ...] = (),
        qualified_scm: tuple[SourceManagement, ...] = (),
        qualified_baselines: QualifiedBaselineReader | None = None,
        qualified_readiness: QualifiedReadinessReader | None = None,
        artifact_binding: str | None = None,
        knowledge: Knowledge | None = None,
        review_binding: ReviewProducerBinding | None = None,
    ) -> None:
        if (
            owner.role != "owner"
            or owner.actor_id != policy.authority.owner_id
            or verification.reference != policy.reference
            or (
                artifact_binding is None
                and (
                    not verification.reviewer_required
                    or not {"paths", "structural", "commands"}.issubset(verification.checks)
                    or review_binding is not None
                )
            )
            or (
                artifact_binding is not None
                and (
                    not SHA256.fullmatch(artifact_binding)
                    or verification.checks[0] != "artifact_integrity"
                    or intake is not None
                    or dependencies is not None
                    or qualified_work
                    or qualified_scm
                    or qualified_baselines is not None
                    or qualified_readiness is not None
                    or (type(review_binding) is ReviewProducerBinding) != verification.reviewer_required
                    or (review_binding is not None and review_binding.reviewer_id not in policy.evidence_producers)
                )
            )
            or "independent_review" in verification.checks
            or policy.work_budget is None
            or policy.project_budget is None
            or policy.project_id is None
        ):
            raise IntakeRefused("trusted owner, finite work envelope and required independent review must be bound")
        self.store, self.intake, self.dependencies = store, intake, dependencies
        self.artifact_binding, self.knowledge = artifact_binding, knowledge
        self.review_binding = review_binding
        self.owner, self.policy, self.verification, self.clock = owner, policy, verification, clock
        if any(driver.binding.family != "work" for driver in qualified_work) or len(
            {driver.binding for driver in qualified_work}
        ) != len(qualified_work):
            raise IntakeRefused("distinct explicitly bound work drivers required")
        self.qualified_work = qualified_work
        if any(driver.binding.family != "scm" for driver in qualified_scm) or len(
            {driver.binding for driver in qualified_scm}
        ) != len(qualified_scm):
            raise IntakeRefused("distinct explicitly bound SCM drivers required")
        self.qualified_scm, self.qualified_baselines = qualified_scm, qualified_baselines
        self.qualified_readiness = qualified_readiness
        profile = object_from(execution_profile)
        if (
            set(profile) != {"harness", "provider", "model", "effort", "trust"}
            or profile["harness"] not in {"kilo-pull", "codex", "kilo-pull+codex"}
            or (artifact_binding is not None and profile["harness"] != "kilo-pull")
            or profile["trust"] != "trusted_development"
            or any(
                value is not None and (type(value) is not str or not value)
                for value in (profile["provider"], profile["model"], profile["effort"])
            )
        ):
            raise IntakeRefused("closed owner-bound basic harness profile required; no secrets or executable recipes")
        self.execution_profile = execution_profile
        self.execution_reference = self._execution_reference()
        self._record("ordinary-harness:" + digest(execution_profile), {"profile": profile})

    def _execution_reference(self) -> str:
        if self.artifact_binding is None:
            return "basic-harness-policy:" + digest(self.execution_profile)
        return "artifact-pull-policy:v5:" + digest(
            encode(
                [
                    self.execution_profile.decode(),
                    self.artifact_binding,
                    self.verification.reference.payload(),
                    self.verification.checks,
                    self.verification.reviewer_required,
                    None if self.review_binding is None else asdict(self.review_binding),
                    sorted(self.policy.evidence_producers),
                    getattr(self.knowledge, "scope_reference", None),
                ]
            )
        )

    def observe_qualified_dependencies(
        self,
        driver: WorkManagement,
        subject: DriverSubject,
        classifications: tuple[tuple[str, bool], ...],
        *,
        obligation: EdgeObligation | None = None,
    ) -> QualifiedDependencyCut:
        """Read an inert qualified cut; this does not approve or admit a Program."""
        if subject.binding != driver.binding or subject.binding.family != "work" or subject.revision is None:
            raise IntakeRefused("exact independently bound work subject required")
        work = driver.work(subject.key)
        if work.fact.subject != subject:
            raise IntakeRefused("qualified work subject changed or is unavailable")
        return QualifiedDependencyCut.capture(work, classifications, self.clock(), obligation=obligation)

    def recheck_qualified_dependencies(self, driver: WorkManagement, cut: QualifiedDependencyCut) -> None:
        """Reobserve an inert cut without renewing its original freshness or granting authority."""
        if driver.binding != cut.subject.binding:
            raise IntakeRefused("qualified work driver binding differs")
        current = driver.work(cut.subject.key)
        cut.recheck(current, self.clock())

    def prepare_qualified(
        self,
        task_id: str,
        declaration: Declaration,
        cut: QualifiedDependencyCut,
        source: DriverSubject,
        *,
        relevance_reason: str,
        ci_subjects: tuple[DriverSubject, ...] = (),
        ci_profile: DriverSubject | None = None,
    ) -> QualifiedDraft:
        """Capture inert qualified meaning from explicitly configured trusted producers."""
        drivers = {driver.binding: driver for driver in self.qualified_scm}
        driver = drivers.get(source.binding)
        if (
            driver is None
            or source.kind != "ref"
            or source.revision is None
            or self.qualified_baselines is None
            or self.qualified_readiness is None
        ):
            raise IntakeRefused("exact SCM ref and baseline producer required")
        observed = driver.ref(source.key)
        now = self.clock()
        observed.require_current(now)
        if (
            observed.subject != source
            or not observed.complete
            or not observed.qualification
            or driver.binding != source.binding
        ):
            raise IntakeRefused("qualified source observation changed or is incomplete")
        baseline = self.qualified_baselines.read_baseline(source, digest(encode(declaration.value["recipes"])))
        if baseline is None or baseline.source != source or not baseline.proof:
            raise IntakeRefused("exact qualified baseline unavailable")
        if "ci" in self.verification.checks and not ci_subjects and ci_profile is None:
            raise IntakeRefused("required candidate CI subjects unavailable")
        readiness = self.qualified_readiness.read_readiness(cut, source, declaration)
        if readiness is None:
            raise IntakeRefused("qualified relevance unavailable")
        baseline = replace(baseline, observed_at=self._qualified_baseline_age(baseline))
        readiness = replace(readiness, observed_at=self._qualified_readiness_age(readiness))
        return QualifiedDraft(
            task_id,
            declaration,
            cut,
            baseline,
            readiness,
            observed.observation_digest,
            observed.provenance,
            observed.qualification,
            observed.observed_at,
            observed.fresh_until,
            relevance_reason,
            ci_subjects,
            ci_profile,
        )

    def _qualified_baseline_age(self, baseline: QualifiedBaseline) -> int:
        return self._qualified_receipt_age("baseline", baseline.meaning, baseline.observed_at)

    def _qualified_readiness_age(self, readiness: QualifiedReadiness) -> int:
        return self._qualified_receipt_age("readiness", readiness.meaning, readiness.observed_at)

    def _qualified_receipt_age(self, kind: str, meaning: dict[str, object], observed_at: int) -> int:
        prefix = f"ordinary-program:qualified-{kind}-age:"
        ages = [observed_at]
        if kind == "baseline":
            for operation in self.store.operations("ordinary:"):
                if not (
                    operation.operation_id.startswith("ordinary:baseline-age:")
                    or operation.operation_id.startswith("ordinary:record:ordinary-draft:")
                    or re.fullmatch(r"ordinary:[A-Za-z0-9_-]+:draft:[1-9][0-9]*", operation.operation_id)
                ):
                    continue
                raw = self.store.find_artifact(operation.operation_id, "record")
                if raw is None:
                    raise IntakeRefused("legacy receipt age record is incomplete")
                request = object_from(encode(object_from(operation.request_json.encode()).get("request")))
                if (
                    operation.effect_key != operation.operation_id
                    or operation.attempts
                    or request != {"kind": "ordinary-intake-record", "version": 1, "bytes": raw.decode()}
                ):
                    raise IntakeRefused("legacy receipt age record differs")
                value = object_from(raw)
                if value.get("kind") == "ordinary-draft":
                    evidence = draft_from(raw).evidence
                    old_producer, old_reference, age = (
                        evidence.baseline_producer,
                        evidence.baseline_reference,
                        evidence.observed_at,
                    )
                elif value.get("kind") == "ordinary-baseline-age":
                    identity = object_from(encode(value.get("identity")))
                    if (
                        set(value) != {"kind", "version", "identity", "observed_at"}
                        or type(value["version"]) is not int
                        or value["version"] != 1
                        or type(value["observed_at"]) is not int
                        or value["observed_at"] < 0
                        or operation.operation_id
                        != "ordinary:baseline-age:" + digest(encode(identity)) + ":" + str(value["observed_at"])
                    ):
                        raise IntakeRefused("legacy baseline age record differs")
                    old_producer, old_reference, age = (
                        identity.get("baseline_producer"),
                        identity.get("baseline_reference"),
                        value["observed_at"],
                    )
                else:
                    raise IntakeRefused("unexpected legacy receipt age record")
                if (old_producer, old_reference) == (meaning["producer"], meaning["reference"]):
                    ages.append(age)
        for operation in self.store.operations(prefix):
            raw = self.store.find_artifact(operation.operation_id, "record")
            if raw is None:
                raise IntakeRefused("qualified receipt age record is incomplete")
            value = object_from(raw)
            old_meaning = object_from(encode(value.get("meaning")))
            request = object_from(encode(object_from(operation.request_json.encode()).get("request")))
            if (
                set(value) != {"meaning", "observed_at"}
                or type(value["observed_at"]) is not int
                or value["observed_at"] < 0
                or type(old_meaning.get("producer")) is not str
                or type(old_meaning.get("reference")) is not str
                or operation.operation_id != prefix + digest(encode(old_meaning)) + ":" + str(value["observed_at"])
                or operation.effect_key != operation.operation_id
                or operation.attempts
                or request != {"kind": "ordinary-intake-record", "version": 1, "bytes": raw.decode()}
            ):
                raise IntakeRefused("qualified receipt age record differs")
            if (old_meaning["producer"], old_meaning["reference"]) == (meaning["producer"], meaning["reference"]):
                ages.append(value["observed_at"])
        earliest = min(ages)
        if observed_at < min(ages[1:], default=observed_at + 1):
            self._record(
                prefix + digest(encode(meaning)) + ":" + str(earliest), {"meaning": meaning, "observed_at": earliest}
            )
        return earliest

    def propose(
        self,
        program_id: str,
        objective: str,
        selections: tuple[tuple[str, IssueSubject, Declaration], ...],
        *,
        qualified_cuts: tuple[QualifiedDependencyCut, ...] = (),
        qualified_drafts: tuple[QualifiedDraft, ...] = (),
    ) -> OrdinaryProposal:
        if self.intake is None or self.dependencies is None:
            raise IntakeRefused("engineering intake is not configured")
        drafts: list[Draft] = []
        received: list[DependencyEvidence] = []
        for task_id, subject, declaration in selections:
            history = self.intake.history(task_id)
            draft = self.intake.prepare(
                task_id, subject, declaration, expected_parent=None if not history else history[-1].digest
            )
            drafts.append(draft)
            received.append(self.dependencies.read_dependencies(subject))
        proposal = OrdinaryProposal(
            program_id, objective, tuple(drafts), tuple(received), qualified_cuts, qualified_drafts
        )
        self._spec(proposal, None)  # Core validates missing references, outputs and finite DAG/cycles.
        self._record(f"ordinary-program:proposal:{proposal.digest}", proposal.payload)
        return proposal

    def propose_artifacts(self, program_id: str, objective: str, plan: ArtifactPlan) -> OrdinaryProposal:
        """Prepare inert owner-selected meaning without tracker or Git facts."""
        proposal = OrdinaryProposal(program_id, objective, (), (), artifact_plan=plan)
        self._spec(proposal, None)
        self._record(f"ordinary-program:proposal:{proposal.digest}", proposal.payload)
        return proposal

    def _observe_source(self, subject: DriverSubject) -> DriverFact:
        knowledge = self.knowledge
        if knowledge is None or knowledge.binding != subject.binding or subject.revision is None:
            raise IntakeRefused("exact configured knowledge source unavailable")
        # This existing contract checks the pinned digest of the live path, not a version archive.
        binding = subject.binding
        if (binding.family, binding.implementation, binding.version, binding.api_version, subject.kind) != (
            "knowledge",
            "local-documents",
            "1",
            "file-snapshot-v1",
            "document",
        ):
            raise IntakeRefused("knowledge binding does not establish current applicability for artifact Programs")
        fact = knowledge.content(subject.key, subject.revision)
        if (
            knowledge.binding != binding
            or self.knowledge is not knowledge
            or not isinstance(getattr(knowledge, "scope_reference", None), str)
            or self.execution_reference != self._execution_reference()
        ):
            raise IntakeRefused("configured artifact knowledge source changed during observation")
        return fact

    def _require_source(self, subject: DriverSubject, fact: DriverFact, now: int) -> None:
        fact.require_current(now)
        if (
            fact.subject != subject
            or not fact.complete
            or fact.qualification
            != "authorized-local-file-snapshot;presence-and-rights-rechecked;not-a-document-version-service"
            or now >= fact.observed_at + self.policy.freshness_seconds
        ):
            raise IntakeRefused("required source revision, current rights or provenance unavailable")

    def artifact_source_cut(
        self,
        plan: ArtifactPlan,
        work_unit: str | None,
        expires_at: int,
        *,
        after_reads: Callable[[], None] | None = None,
    ) -> dict[str, DriverFact]:
        applicable: set[str] | None = None
        if work_unit is not None:
            stages = {stage.unit: stage for stage in plan.stages}
            applicable = set()
            visited: set[str] = set()
            pending = [work_unit]
            while pending:
                unit = pending.pop()
                if unit not in visited:
                    stage = stages[unit]
                    visited.add(unit)
                    applicable.update(stage.inputs)
                    pending.extend(stage.predecessors)
        facts = {
            name: (source, self._observe_source(source))
            for name, source in plan.sources
            if applicable is None or name in applicable
        }
        if after_reads is not None:
            after_reads()
        now = self.clock()
        if now >= expires_at:
            raise IntakeRefused("original artifact Program approval expired")
        for source, fact in facts.values():
            self._require_source(source, fact, now)
        return {name: fact for name, (_, fact) in facts.items()}

    def _record(self, key: str, payload: dict[str, object]) -> bytes:
        raw = encode(payload)
        self.store.intent(key, key, {"kind": "ordinary-intake-record", "version": 1, "bytes": raw.decode()})
        self.store.finalize_artifact(key, "record", raw)
        return raw

    def _check_qualified_verification_order(self, proposal: OrdinaryProposal) -> None:
        if proposal.qualified_drafts and self.verification.checks[:2] != ("paths", "structural"):
            raise IntakeRefused("qualified tooling requires path and structural checks first")

    def _check_qualified_ci_selection(self, draft: QualifiedDraft) -> None:
        if (not draft.ci_subjects and draft.ci_profile is None) != ("ci" not in self.verification.checks):
            raise IntakeRefused("qualified CI check and exact build selection must agree")

    def _spec(self, proposal: OrdinaryProposal, previous: Program | None) -> ProgramSpec:
        if (proposal.artifact_plan is None) != (self.artifact_binding is None):
            raise IntakeRefused("proposal and configured Program profile differ")
        if proposal.artifact_plan is not None:
            return self._artifact_spec(proposal, proposal.artifact_plan, previous)
        if previous is not None and any(
            item.name == "ordinary:artifact-profile" for item in previous.spec.initial_inputs
        ):
            raise IntakeRefused("an existing artifact Program cannot switch evidence arms")
        self._check_qualified_verification_order(proposal)
        if any(cut.required for cut in proposal.qualified_cuts):
            raise IntakeRefused("qualified predecessors cannot yet be mapped to ordinary work units")
        identities = {
            (item.evidence.subject.origin, item.evidence.subject.repository, item.evidence.subject.issue): item.task_id
            for item in proposal.drafts
        }
        if len(identities) != len(proposal.drafts):
            raise IntakeRefused("one unambiguous obligation per selected native issue required")
        inputs = [
            InputBinding("ordinary-declaration", "sha256:" + proposal.digest),
            InputBinding("ordinary-harness-policy", self.execution_reference),
        ]
        units: list[WorkUnit] = []
        for draft, dependency in zip(proposal.drafts, proposal.dependencies, strict=True):
            if not dependency.complete or any(item not in identities for item in dependency.required):
                raise IntakeRefused(
                    "required native predecessor is unknown, unsupported or outside the approved finite Program"
                )
            predecessors = tuple(sorted(identities[item] for item in dependency.required))
            name = f"meaning:{draft.task_id}"
            inputs.append(InputBinding(name, "sha256:" + digest(encode(draft.payload()))))
            units.append(
                WorkUnit(
                    draft.task_id,
                    cast(str, draft.declaration.value["outcome"]),
                    predecessors,
                    frozenset(
                        {
                            name,
                            "ordinary-declaration",
                            "ordinary-harness-policy",
                            *(f"result:{item}" for item in predecessors),
                        }
                    ),
                    frozenset({f"result:{draft.task_id}"}),
                    self.verification.checks,
                    self.policy.reference,
                )
            )
        qualified_ids = {item.cut.subject: item.task_id for item in proposal.qualified_drafts}
        qualified_by_subject = {item.cut.subject: item for item in proposal.qualified_drafts}
        for draft in proposal.qualified_drafts:
            self._check_qualified_ci_selection(draft)
            if any(required not in qualified_ids for required in draft.cut.required):
                raise IntakeRefused("qualified predecessor is outside the exact approved Program")
            if any(
                (
                    qualified_by_subject[required].baseline.source.binding,
                    qualified_by_subject[required].baseline.source.revision,
                )
                != (draft.baseline.source.binding, draft.baseline.source.revision)
                for required in draft.cut.required
            ):
                raise IntakeRefused("qualified predecessor source repository or base differs")
            predecessors = tuple(sorted(qualified_ids[item] for item in draft.cut.required))
            name = f"meaning:{draft.task_id}"
            inputs.append(InputBinding(name, "sha256:" + digest(encode(draft.payload()))))
            units.append(
                WorkUnit(
                    draft.task_id,
                    cast(str, draft.declaration.value["outcome"]),
                    predecessors,
                    frozenset(
                        {
                            name,
                            "ordinary-declaration",
                            "ordinary-harness-policy",
                            *(f"result:{item}" for item in predecessors),
                        }
                    ),
                    frozenset({f"result:{draft.task_id}"}),
                    self.verification.checks,
                    self.policy.reference,
                )
            )
        # Core criteria name executable trusted predicates. The complete natural
        # language meaning remains an immutable input and is mandatory review input.
        criteria = self.verification.checks
        if previous is None:
            return ProgramSpec(
                proposal.program_id,
                proposal.objective,
                tuple(units),
                tuple(inputs),
                self.policy.budget,
                self.policy.authority,
                acceptance_criteria=criteria,
                policy_references=(self.policy.reference,),
            )
        return previous.spec.amend(
            SpecAmendment(
                previous.spec.revision,
                objective=proposal.objective,
                work_units=tuple(units),
                initial_inputs=tuple(inputs),
                budget=self.policy.budget,
                authority=self.policy.authority,
                acceptance_criteria=criteria,
                policy_references=(self.policy.reference,),
            )
        )

    def _artifact_spec(self, proposal: OrdinaryProposal, plan: ArtifactPlan, previous: Program | None) -> ProgramSpec:
        selected = {name for stage in plan.stages for name in stage.inputs}
        if any(name not in selected for name, _ in plan.sources):
            raise IntakeRefused("every selected source must be consumed by a WorkUnit")
        inputs = [InputBinding(name, source.reference) for name, source in plan.sources]
        inputs.append(InputBinding("ordinary:artifact-profile", self._execution_reference()))
        units: list[WorkUnit] = []
        for stage in plan.stages:
            name = f"ordinary:stage:{stage.unit}"
            inputs.append(InputBinding(name, "sha256:" + digest(encode(stage.payload))))
            units.append(
                WorkUnit(
                    stage.unit,
                    stage.method,
                    stage.predecessors,
                    frozenset((*stage.inputs, name, "ordinary:artifact-profile")),
                    frozenset(stage.outputs),
                    self.verification.checks,
                    self.policy.reference,
                )
            )
        if previous is None:
            return ProgramSpec(
                proposal.program_id,
                proposal.objective,
                tuple(units),
                tuple(inputs),
                self.policy.budget,
                self.policy.authority,
                acceptance_criteria=self.verification.checks,
                policy_references=(self.policy.reference,),
            )
        if not any(item.name == "ordinary:artifact-profile" for item in previous.spec.initial_inputs):
            raise IntakeRefused("an existing Git Program cannot switch evidence arms")
        return previous.spec.amend(
            SpecAmendment(
                previous.spec.revision,
                objective=proposal.objective,
                work_units=tuple(units),
                initial_inputs=tuple(inputs),
                budget=self.policy.budget,
                authority=self.policy.authority,
                acceptance_criteria=self.verification.checks,
                policy_references=(self.policy.reference,),
            )
        )

    def current(
        self, proposal: OrdinaryProposal, expires_at: int, *, work_unit: str | None = None, check_sources: bool = True
    ) -> None:
        if proposal.artifact_plan is not None:
            self.approval_scope(proposal)
            if check_sources:
                self.artifact_source_cut(proposal.artifact_plan, work_unit, expires_at)
            elif self.clock() >= expires_at:
                raise IntakeRefused("original artifact Program approval expired")
            return
        if self.intake is None or self.dependencies is None:
            raise IntakeRefused("engineering producers unavailable")
        # Complete network/source/history reads before the final pure temporal cut.
        self._check_qualified_verification_order(proposal)
        reads = tuple(self.intake.reader.read(item.evidence.subject, item.declaration) for item in proposal.drafts)
        edges = tuple(self.dependencies.read_dependencies(item.evidence.subject) for item in proposal.drafts)
        drivers = {driver.binding: driver for driver in self.qualified_work}
        qualified_reads: list[WorkObservation] = []
        cuts = (*proposal.qualified_cuts, *(item.cut for item in proposal.qualified_drafts))
        for cut in cuts:
            driver = drivers.get(cut.subject.binding)
            if driver is None or driver.binding != cut.subject.binding:
                raise IntakeRefused("qualified work driver unavailable or changed")
            qualified_reads.append(driver.work(cut.subject.key))
            if driver.binding != cut.subject.binding:
                raise IntakeRefused("qualified work driver changed during observation")
        scm = {driver.binding: driver for driver in self.qualified_scm}
        qualified_sources: list[DriverFact] = []
        baseline_ages: list[int] = []
        readiness_ages: list[int] = []
        readiness_deadlines: list[int] = []
        for draft in proposal.qualified_drafts:
            driver = scm.get(draft.baseline.source.binding)
            if driver is None or self.qualified_baselines is None or self.qualified_readiness is None:
                raise IntakeRefused("qualified SCM, baseline or relevance producer unavailable")
            source = driver.ref(draft.baseline.source.key)
            baseline = self.qualified_baselines.read_baseline(draft.baseline.source, draft.baseline.recipe_digest)
            readiness = self.qualified_readiness.read_readiness(draft.cut, draft.baseline.source, draft.declaration)
            if (
                driver.binding != draft.baseline.source.binding
                or baseline is None
                or not baseline.proof
                or baseline.meaning != draft.baseline.meaning
                or readiness is None
                or readiness.meaning != draft.readiness.meaning
            ):
                raise IntakeRefused("qualified source or baseline identity changed")
            baseline_ages.append(self._qualified_baseline_age(baseline))
            readiness_ages.append(self._qualified_readiness_age(readiness))
            readiness_deadlines.append(readiness.fresh_until)
            qualified_sources.append(source)
            if readiness.owner_actor != self.owner.actor_id:
                raise IntakeRefused("authenticated owner required")
            OrdinaryIntake.validate_shared_policy(
                self.owner,
                draft.declaration,
                self.policy,
                baseline.producer,
                baseline.reference,
                baseline.result,
                readiness.producer,
            )
        ages: list[int] = []
        for draft, received in zip(proposal.drafts, reads, strict=True):
            self.intake.validate_authority(self.owner, draft, self.policy, received)
            ages.append(self.intake.baseline_age(received))
        for original, current in zip(proposal.dependencies, edges, strict=True):
            if current.meaning != original.meaning or not current.complete:
                raise IntakeRefused("native dependency meaning changed; explicit proposal amendment required")
        minimum = min(
            *(item.evidence.observed_at + self.policy.freshness_seconds for item in proposal.drafts),
            *(item.observed_at + self.policy.freshness_seconds for item in reads),
            *(age + self.policy.freshness_seconds for age in ages),
            *(item.fresh_until for item in (*proposal.dependencies, *edges)),
            *(item.fresh_until for item in cuts),
            *(item.observed_at + self.policy.freshness_seconds for item in cuts),
            *(item.fact.fresh_until for item in qualified_reads),
            *(item.fact.observed_at + self.policy.freshness_seconds for item in qualified_reads),
            *(item.source_fresh_until for item in proposal.qualified_drafts),
            *(item.source_observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
            *(item.fresh_until for item in qualified_sources),
            *(item.observed_at + self.policy.freshness_seconds for item in qualified_sources),
            *(item.baseline.observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
            *(item + self.policy.freshness_seconds for item in baseline_ages),
            *(item.readiness.observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
            *(item + self.policy.freshness_seconds for item in readiness_ages),
            *(item.readiness.fresh_until for item in proposal.qualified_drafts),
            *readiness_deadlines,
        )
        if expires_at > minimum:
            raise IntakeRefused("received evidence narrows the original deadline; explicit approval amendment required")
        now = self.clock()
        for draft, received, age in zip(proposal.drafts, reads, ages, strict=True):
            OrdinaryIntake.check_time(draft, self.policy, received, expires_at, age, now)
        if any(not item.observed_at <= now <= item.fresh_until for item in (*proposal.dependencies, *edges)):
            raise IntakeRefused("original dependency observation expired; refresh and explicitly approve")
        for cut, received in zip(cuts, qualified_reads, strict=True):
            cut.recheck(received, now)
        for draft, source, age, ready_age in zip(
            proposal.qualified_drafts, qualified_sources, baseline_ages, readiness_ages, strict=True
        ):
            source.require_current(now)
            if (
                source.subject != draft.baseline.source
                or not source.complete
                or source.observation_digest != draft.source_digest
                or source.provenance != draft.source_provenance
                or source.qualification != draft.source_qualification
                or not draft.source_observed_at <= now <= draft.source_fresh_until
                or age > now
                or draft.baseline.observed_at > now
                or ready_age > now
                or draft.readiness.observed_at > now
            ):
                raise IntakeRefused("qualified source or baseline changed, expired or is from the future")

    def check_proposal_record(self, proposal: OrdinaryProposal) -> None:
        """Require the exact durable proposal used by approval recovery."""
        raw_proposal = encode(proposal.payload)
        if self.store.find_artifact(f"ordinary-program:proposal:{digest(raw_proposal)}", "record") != raw_proposal:
            raise IntakeRefused("exact proposal record is unavailable")

    def check_approval_provisioning(self, proposal: OrdinaryProposal) -> None:
        """Check the bound approval surface, not whether any request would be accepted."""
        self.check_proposal_record(proposal)
        self.approval_scope(proposal)
        if any(
            budget is not None and budget.strict_inference
            for budget in (self.policy.project_budget, self.policy.work_budget)
        ):
            raise IntakeRefused("strict inference bounds unavailable for the installed profiles")
        work = {driver.binding for driver in self.qualified_work}
        if any(cut.subject.binding not in work for cut in proposal.qualified_cuts) or any(
            draft.cut.subject.binding not in work for draft in proposal.qualified_drafts
        ):
            raise IntakeRefused("qualified work driver unavailable or changed")
        if proposal.qualified_drafts:
            self._check_qualified_verification_order(proposal)
            for draft in proposal.qualified_drafts:
                self._check_qualified_ci_selection(draft)
            scm = {driver.binding for driver in self.qualified_scm}
            if (
                self.qualified_baselines is None
                or self.qualified_readiness is None
                or any(draft.baseline.source.binding not in scm for draft in proposal.qualified_drafts)
            ):
                raise IntakeRefused("qualified SCM, baseline or relevance producer unavailable")

    def approval_scope(self, proposal: OrdinaryProposal) -> dict[str, object]:
        """Canonical owner-visible inputs that determine the approval's meaning."""
        if self.owner.role != "owner" or self.owner.actor_id != self.policy.authority.owner_id:
            raise IntakeRefused("owner binding is invalid")
        if (
            self.verification.reference != self.policy.reference
            or (proposal.artifact_plan is None) != (self.artifact_binding is None)
            or (
                self.artifact_binding is None
                and (
                    not self.verification.reviewer_required
                    or not {"paths", "structural", "commands"}.issubset(self.verification.checks)
                )
            )
            or (self.artifact_binding is not None and self.verification.checks[0] != "artifact_integrity")
            or "independent_review" in self.verification.checks
            or self.policy.work_budget is None
            or self.policy.project_budget is None
            or self.policy.project_id is None
        ):
            raise IntakeRefused("verification policy binding is invalid")
        profile = object_from(self.execution_profile)
        if (
            set(profile) != {"harness", "provider", "model", "effort", "trust"}
            or profile["harness"] not in {"kilo-pull", "codex", "kilo-pull+codex"}
            or profile["trust"] != "trusted_development"
            or any(
                value is not None and (type(value) is not str or not value)
                for value in (profile["provider"], profile["model"], profile["effort"])
            )
            or self.execution_reference != self._execution_reference()
            or (self.artifact_binding is not None and profile["harness"] != "kilo-pull")
        ):
            raise IntakeRefused("execution profile binding is invalid")
        scope: dict[str, object] = {
            "kind": "ordinary-approval-scope",
            "version": 1,
            "owner": self.owner.actor_id,
            "proposal": proposal.payload,
            "policy": self.policy.payload(),
            "verification": {
                "reference": self.verification.reference.payload(),
                "checks": list(self.verification.checks),
                "reviewer_required": self.verification.reviewer_required,
            },
            "execution_profile": profile,
            "execution_reference": self.execution_reference,
        }
        if proposal.qualified_cuts or proposal.qualified_drafts:
            scope["qualified_work_bindings"] = [asdict(driver.binding) for driver in self.qualified_work]
        if proposal.qualified_drafts:
            scope["qualified_scm_bindings"] = [asdict(driver.binding) for driver in self.qualified_scm]
        if self.artifact_binding is not None:
            scope["artifact_binding"] = self.artifact_binding
            scope["review_binding"] = None if self.review_binding is None else asdict(self.review_binding)
        return scope

    def approve(
        self,
        proposal: OrdinaryProposal,
        *,
        decision_id: str,
        expires_at: int,
        expected_revision: int | None = None,
        final_guard: Callable[[], None] | None = None,
    ) -> OrdinaryApproval:
        self.check_proposal_record(proposal)
        if any(
            cut.obligation is not None and cut.obligation.decision_reference != decision_id
            for cut in (*proposal.qualified_cuts, *(item.cut for item in proposal.qualified_drafts))
        ):
            raise IntakeRefused("visible dependency scope must bind this exact owner decision")
        # The caller's expiry is an upper bound. Original producer evidence may
        # expire earlier; bind that bound into the boot-clock work envelope too.
        if proposal.drafts and self.intake is None:
            raise IntakeRefused("engineering baseline unavailable")
        intake = cast(OrdinaryIntake, self.intake)
        expires_at = min(
            [
                expires_at,
                *(item.evidence.observed_at + self.policy.freshness_seconds for item in proposal.drafts),
                *(intake.baseline_age(item.evidence) + self.policy.freshness_seconds for item in proposal.drafts),
                *(item.fresh_until for item in proposal.dependencies),
                *(item.fresh_until for item in proposal.qualified_cuts),
                *(item.cut.fresh_until for item in proposal.qualified_drafts),
                *(item.cut.observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
                *(item.source_fresh_until for item in proposal.qualified_drafts),
                *(item.source_observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
                *(item.baseline.observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
                *(item.readiness.observed_at + self.policy.freshness_seconds for item in proposal.qualified_drafts),
                *(item.readiness.fresh_until for item in proposal.qualified_drafts),
            ]
        )
        previous = self.store.find_program(proposal.program_id)
        if expected_revision is not None:
            if type(expected_revision) is not int or expected_revision < -1:
                raise IntakeRefused("caller expected revision is invalid")
            actual_revision = -1 if previous is None else previous.revision
            if actual_revision != expected_revision:
                raise IntakeRefused("caller expected revision is stale")
        key = f"ordinary-program:approval:{decision_id}"
        prior = self.store.find_artifact(key, "record")
        # Recovery is the same decision, not another amendment or a renewed expiry.
        if prior is not None:
            expected = encode(
                {
                    "proposal": proposal.digest,
                    "policy": self.policy.digest,
                    "issuer": self.owner.actor_id,
                    "expires_at": expires_at,
                    "spec": None if previous is None else previous.spec.digest,
                    "execution": self.execution_reference,
                }
            )
            if prior != expected or previous is None:
                raise IntakeRefused("approval identity changed")
            return OrdinaryApproval(proposal, self.policy.digest, decision_id, expires_at, previous)
        self.current(proposal, expires_at)
        if final_guard is not None:
            final_guard()
        spec = self._spec(proposal, previous)
        record = {
            "proposal": proposal.digest,
            "policy": self.policy.digest,
            "issuer": self.owner.actor_id,
            "expires_at": expires_at,
            "spec": spec.digest,
            "execution": self.execution_reference,
        }
        raw = encode(record)
        if self.policy.work_budget is None or self.policy.project_budget is None or self.policy.project_id is None:
            raise IntakeRefused("finite work and project envelopes are required")
        amendment = (
            None
            if previous is None
            else AmendProgramSpec(
                previous.revision,
                self.owner.actor_id,
                SpecAmendment(
                    previous.spec.revision,
                    objective=spec.objective,
                    work_units=spec.work_units,
                    initial_inputs=spec.initial_inputs,
                    budget=spec.budget,
                    authority=spec.authority,
                    acceptance_criteria=spec.acceptance_criteria,
                    policy_references=spec.policy_references,
                ),
            )
        )
        program = self.store.accept_work_budget(
            spec,
            key,
            self.policy.project_id,
            self.policy.project_budget,
            self.policy.work_budget,
            expires_at,
            amendment=amendment,
            records=((key, {"kind": "ordinary-intake-record", "version": 1, "bytes": raw.decode()}, raw),),
            validate=lambda: self.current(proposal, expires_at),
            final_guard=final_guard,
            expected_revision=expected_revision,
        )
        return OrdinaryApproval(proposal, self.policy.digest, decision_id, expires_at, program)

    def activate(self, approved: OrdinaryApproval) -> Program:
        if approved.proposal.artifact_plan is None:
            self.check(approved)
        else:
            self.check_artifact_approval(approved, check_sources=False)
        program = self.store.load(approved.program.program_id)
        if program.status.value in {"active", "completed"}:
            return program
        return self.store.admit(
            program.program_id,
            f"ordinary-activate:{approved.decision_id}",
            ActivateProgram(program.revision, self.owner.actor_id),
        )

    def recover(self, decision_id: str) -> OrdinaryApproval:
        """Read the exact installed decision without discovery or renewed authority."""
        record = object_from(self.store.artifact(f"ordinary-program:approval:{decision_id}", "record"))
        raw = self.store.artifact(f"ordinary-program:proposal:{record['proposal']}", "record")
        proposal = proposal_from(raw)
        program = self.store.load(proposal.program_id)
        if (
            encode(proposal.payload) != raw
            or proposal.digest != record["proposal"]
            or record["policy"] != self.policy.digest
            or record["issuer"] != self.owner.actor_id
            or record["execution"] != self.execution_reference
            or record["spec"] != program.spec.digest
            or any(
                cut.obligation is not None and cut.obligation.decision_reference != decision_id
                for cut in (*proposal.qualified_cuts, *(item.cut for item in proposal.qualified_drafts))
            )
        ):
            raise IntakeRefused("historical approval, current policy or specification differs")
        return OrdinaryApproval(proposal, self.policy.digest, decision_id, cast(int, record["expires_at"]), program)

    def stop(self, approved: OrdinaryApproval, reason: str, *, expected_revision: int | None = None) -> None:
        if not reason.strip() or self.recover(approved.decision_id).proposal != approved.proposal:
            raise IntakeRefused("exact owner decision and substantive STOP reason required")
        program = self.store.load(approved.program.program_id)
        if expected_revision is not None and program.revision != expected_revision:
            raise IntakeRefused("caller expected revision is stale")
        self.store.stop_ordinary_program(
            program.program_id,
            "ordinary-stop:" + approved.decision_id,
            self.owner.actor_id,
            "ordinary-owner-stop:" + approved.decision_id,
            expected_revision=expected_revision,
        )

    def check(self, approved: OrdinaryApproval) -> None:
        self._check_approval(approved)

    def check_artifact_approval(
        self, approved: OrdinaryApproval, *, work_unit: str | None = None, check_sources: bool = True
    ) -> None:
        if approved.proposal.artifact_plan is None:
            raise IntakeRefused("artifact approval required")
        self._check_approval(approved, work_unit=work_unit, check_sources=check_sources)

    def _check_approval(
        self, approved: OrdinaryApproval, *, work_unit: str | None = None, check_sources: bool = True
    ) -> None:
        key = f"ordinary-program:approval:{approved.decision_id}"
        if any(
            cut.obligation is not None and cut.obligation.decision_reference != approved.decision_id
            for cut in (*approved.proposal.qualified_cuts, *(item.cut for item in approved.proposal.qualified_drafts))
        ):
            raise IntakeRefused("visible dependency scope differs from owner decision")

        def read(program: Program) -> None:
            if (
                approved.policy_digest != self.policy.digest
                or self.execution_reference != self._execution_reference()
                or self.store.artifact(key, "record")
                != encode(
                    {
                        "proposal": approved.proposal.digest,
                        "policy": self.policy.digest,
                        "issuer": self.owner.actor_id,
                        "expires_at": approved.expires_at,
                        "spec": approved.program.spec.digest,
                        "execution": self.execution_reference,
                    }
                )
                or program.spec.digest != approved.program.spec.digest
            ):
                raise IntakeRefused("ordinary approval or current Program differs")
            self.current(approved.proposal, approved.expires_at, work_unit=work_unit, check_sources=check_sources)

        captured, _, _ = self.store.program_read_cut(approved.program.program_id, read, self.clock)
        now = self.store.work_decision_time(captured.program_id)
        if now >= approved.expires_at:
            raise IntakeRefused("original boot-clock qualified approval expired")

        def close(program: Program) -> None:
            if (program.revision, program.spec.digest) != (captured.revision, captured.spec.digest):
                raise IntakeRefused("ordinary read cut changed during qualified clock acquisition")

        self.store.program_read_cut(captured.program_id, close, lambda: now)
        self.store.check_work_authority(captured.program_id)

    def client(
        self,
        approved: OrdinaryApproval,
        principal: Principal,
        workspace: OrdinaryWorkspace,
        worker: WorkOwnership,
        control: WorkOwnership,
        reviewer: OrdinaryReviewer | None,
    ) -> "OrdinaryWorkClient":
        if principal.role != "worker" or principal.actor_id not in self.policy.authority.delegated_actor_ids:
            raise IntakeRefused("host-authenticated delegated worker required")
        if (
            workspace.authority_deadline != approved.expires_at
            or (reviewer is not None and reviewer.authority_deadline != approved.expires_at)
            or (reviewer is None and self.verification.reviewer_required)
        ):
            raise IntakeRefused("original approval deadline must be bound into both concrete producer transports")
        if approved.proposal.artifact_plan is not None and (
            worker.mode is not HandoffMode.PULL
            or control.mode is not HandoffMode.PULL
            or getattr(workspace, "artifact_binding", None) != self.artifact_binding
            or not worker.uses_store(self.store)
            or not control.uses_store(self.store)
            or (reviewer is not None and self.review_binding is None)
            or (self.review_binding is not None and getattr(reviewer, "binding", None) != self.review_binding)
        ):
            raise IntakeRefused("exact tracker-free cooperative pull composition required; managed push unavailable")
        return OrdinaryWorkClient(self, approved, principal, workspace, worker, control, reviewer)


class OrdinaryWorkClient:
    """Installed SDK request/report API, with host-bound identity, not request-body roles."""

    def __init__(
        self,
        application: OrdinaryProgram,
        approved: OrdinaryApproval,
        principal: Principal,
        workspace: OrdinaryWorkspace,
        worker: WorkOwnership,
        control: WorkOwnership,
        reviewer: OrdinaryReviewer | None,
    ) -> None:
        self.application, self.approved, self.principal = application, approved, principal
        self.workspace, self.worker, self.control, self.reviewer = workspace, worker, control, reviewer

    def _check_work(self, work_unit: str | None = None, *, check_sources: bool = True) -> None:
        if self.approved.proposal.artifact_plan is None:
            self.application.check(self.approved)
        else:
            if getattr(self.workspace, "artifact_binding", None) != self.application.artifact_binding:
                raise IntakeRefused("configured artifact custody differs from approved scope")
            self.application.check_artifact_approval(self.approved, work_unit=work_unit, check_sources=check_sources)

    def _check_artifact_inputs(self, attempt: AttemptSpec) -> None:
        plan = cast(ArtifactPlan, self.approved.proposal.artifact_plan)
        self._check_work(check_sources=False)
        self.application.artifact_source_cut(
            plan,
            attempt.work_unit_id,
            self.approved.expires_at,
            after_reads=lambda: self.workspace.restore(attempt),
        )

    def request(
        self,
        command_key: str,
        *,
        lease_seconds: int,
        remediation_of: str | None = None,
        expected_revision: int | None = None,
        work_unit: str | None = None,
    ) -> OrdinaryHandoff:
        app, approved = self.application, self.approved
        artifact_profile = approved.proposal.artifact_plan is not None
        if work_unit is not None and not artifact_profile:
            raise IntakeRefused("explicit WorkUnit selection is supported only for artifact Programs")
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision < 0):
            raise IntakeRefused("caller expected revision is invalid")
        program = app.store.load(approved.program.program_id)
        # Command identity is supplied for retry, never a caller-selected Attempt,
        # fence, unit, resource, principal, budget or authority envelope.
        attempt_id = "ordinary-" + digest(encode([program.program_id, command_key]))
        prior = next((item for item in program.attempts if item.attempt_id == attempt_id), None)
        saved_revision = None
        if prior is None:
            self._check_work(check_sources=False)
            program = app.store.load(approved.program.program_id)
            if expected_revision is not None and expected_revision != program.revision:
                raise IntakeRefused("caller expected revision is stale")
            ready = program.ready_work_units
            if artifact_profile:
                ready = tuple(
                    unit
                    for unit in ready
                    if (work_unit is None or unit.id == work_unit)
                    and not any(
                        item.spec.work_unit_id == unit.id
                        and item.spec.spec_digest == program.spec.digest
                        and item.status.value == "finished"
                        and app.store.find_artifact(f"rejection:{item.attempt_id}", "rejected-result") is None
                        for item in program.attempts
                    )
                )
            if not ready:
                raise IntakeRefused("no ready obligation in the approved Program")

            def attempt_for(unit_id: str) -> AttemptSpec:
                return AttemptSpec(
                    attempt_id,
                    program.program_id,
                    unit_id,
                    program.spec.revision,
                    program.spec.digest,
                    program.resolved_inputs(unit_id),
                    workspace_reference=self.workspace.reference,
                    context_reference=f"ordinary-proposal:{approved.proposal.digest}",
                    allocation_reference=app.execution_reference,
                    agent_definition_reference=app.execution_reference,
                    remediation_of=remediation_of,
                )

            if artifact_profile and remediation_of is not None and work_unit is None:
                ready = tuple(unit for unit in ready if unit.id == program.attempt(remediation_of).spec.work_unit_id)
                if not ready:
                    raise IntakeRefused("no ready obligation for exact remediation")
            elif artifact_profile and work_unit is None:
                attempted = {
                    item.spec.work_unit_id for item in program.attempts if item.spec.spec_digest == program.spec.digest
                }
                ready = tuple(unit for unit in ready if unit.id not in attempted)
                if not ready:
                    raise IntakeRefused("no ready obligation without exact remediation lineage")
            unit_id = ready[0].id
            if artifact_profile:
                plan = cast(ArtifactPlan, approved.proposal.artifact_plan)
                for unit in ready:
                    self._check_work(check_sources=False)
                    probe = attempt_for(unit.id)
                    try:
                        app.artifact_source_cut(
                            plan,
                            unit.id,
                            approved.expires_at,
                            after_reads=lambda probe=probe: self.workspace.restore(probe),
                        )
                    except ValueError:
                        self._check_work(check_sources=False)
                        if unit is ready[-1]:
                            raise
                    else:
                        unit_id = unit.id
                        break
            earlier = next(
                (
                    item
                    for item in reversed(program.attempts)
                    if item.spec.work_unit_id == unit_id
                    and (not artifact_profile or item.spec.spec_digest == program.spec.digest)
                ),
                None,
            )
            if earlier is not None and remediation_of != earlier.attempt_id:
                raise IntakeRefused("a successor to rejected work must retain exact remediation lineage")
            if remediation_of is not None:
                source = program.attempt(remediation_of)
                rejection = app.store.find_artifact(f"rejection:{remediation_of}", "rejected-result")
                if (
                    source.spec.work_unit_id != unit_id
                    or rejection is None
                    or (artifact_profile and source.spec.spec_digest != program.spec.digest)
                ):
                    raise IntakeRefused("remediation must address the selected current obligation")
                record = app.store.operation(f"rejection:{remediation_of}")
                disposition = object_from(record.request_json.encode())["request"]
                detail = cast(dict[str, object], disposition)
                if detail.get("product_review_status") not in {
                    None,
                    "changes_requested",
                    "absent",
                } and not (
                    artifact_profile
                    and detail.get("product_review_status") == "approved"
                    and self._artifact_recovery_reason(detail) is not None
                ):
                    raise IntakeRefused(
                        "review uncertainty, comment or owner decision does not authorize automatic remediation"
                    )
            attempt = attempt_for(unit_id)
            saved_revision = app.store.find_artifact(f"ordinary-client:{attempt_id}", "revision")
            revision = program.revision if saved_revision is None else int(saved_revision)
        else:
            attempt = prior.spec
            if remediation_of != attempt.remediation_of or (
                work_unit is not None and work_unit != attempt.work_unit_id
            ):
                raise IntakeRefused("historical request remediation identity differs")
            # Claim replay compares the original expected revision, not current HEAD.
            raw = app.store.artifact(f"ordinary-client:{attempt_id}", "revision")
            revision = int(raw)
        if expected_revision is not None and expected_revision != revision:
            raise IntakeRefused("caller expected revision differs from original command")
        if prior is None and saved_revision is None:
            app.store.intent(
                f"ordinary-client:{attempt_id}",
                f"ordinary-client:{attempt_id}",
                {"kind": "ordinary-intake-record", "version": 1, "bytes": encode({"revision": revision}).decode()},
            )
            app.store.finalize_artifact(f"ordinary-client:{attempt_id}", "revision", str(revision).encode())
        claim = self.worker.claim(command_key, revision, attempt, lease_seconds=lease_seconds)
        if prior is not None and prior.status.value == "prepared" and app.store.find_ordinary_preparation(claim):
            return OrdinaryHandoff(attempt, claim)  # Historical result only; no authority is renewed.
        if prior is None or prior.status.value == "prepared":
            self._check_work(attempt.work_unit_id, check_sources=not artifact_profile)
            claim_revision = None if expected_revision is None else revision + 1
            self.worker.check_current(claim, expected_revision=claim_revision)
            subject = self.workspace.initialize(
                attempt, lambda: self.worker.check_current(claim, expected_revision=claim_revision)
            )
            if self.control.observe(claim) != subject:
                raise IntakeRefused("prepared workspace changed before owner admission")
            if artifact_profile:
                self._check_artifact_inputs(attempt)
            app.store.accept_ordinary_preparation(claim, app.owner.actor_id, subject, expected_revision=claim_revision)
        return OrdinaryHandoff(attempt, claim)

    def start(self, handoff: OrdinaryHandoff, *, expected_revision: int | None = None) -> int | None:
        app = self.application
        if expected_revision is not None:
            if type(expected_revision) is not int or expected_revision < 0:
                raise IntakeRefused("caller expected revision is invalid")
            if app.store.load(handoff.attempt.program_id).revision != expected_revision:
                raise IntakeRefused("caller expected revision is stale")
        self._check_work(check_sources=False)
        if self.approved.proposal.artifact_plan is not None:
            self._check_artifact_handoff(handoff)
            self.worker.check_current(handoff.claim, expected_revision=expected_revision)
        self.control.observe(handoff.claim)
        if self.approved.proposal.artifact_plan is not None:
            self._check_artifact_inputs(handoff.attempt)
            self.worker.check_current(handoff.claim, expected_revision=expected_revision)
        else:
            self.workspace.restore(handoff.attempt)
        if handoff.claim.mode is HandoffMode.MANAGED:
            self.worker.witness(handoff.claim, "start", expected_revision=expected_revision)
        program = app.store.load(handoff.attempt.program_id)
        if expected_revision is not None and program.revision != expected_revision:
            raise IntakeRefused("caller expected revision changed during handoff checks")
        if program.attempt(handoff.attempt.attempt_id).status.value == "prepared":
            app.store.admit(
                program.program_id,
                f"ordinary-start:{handoff.attempt.attempt_id}",
                StartAttempt(program.revision, self.principal.actor_id, handoff.attempt.attempt_id),
            )
        return (
            self.control.dispatch(handoff.claim, handoff.claim.operation_id, lease_seconds=60)
            if handoff.claim.mode is HandoffMode.MANAGED
            else None
        )

    def context(self, handoff: OrdinaryHandoff) -> bytes:
        self._check_work(handoff.attempt.work_unit_id)
        self.worker.observe(handoff.claim)
        if self.approved.proposal.artifact_plan is not None:
            self._check_artifact_handoff(handoff)
            self.worker.check_current(handoff.claim)
            self.workspace.restore(handoff.attempt)
        remediation = handoff.attempt.remediation_of
        remediation_data: dict[str, object] | None = None
        if remediation is not None:
            store = self.application.store
            key = f"rejection:{remediation}"
            raw = store.artifact(key, "rejected-result")
            result = object_from(raw)
            review_operation_id, findings = remediation_context(store, remediation)
            reason = None
            if self.approved.proposal.artifact_plan is not None:
                record = store.operation(key)
                detail = object_from(encode(object_from(record.request_json.encode())["request"]))
                original = store.load(handoff.attempt.program_id).attempt(remediation).spec
                subject = object_from(encode(result["subject"]))
                recovery = self._artifact_recovery_reason(detail)
                if recovery is not None:
                    if (
                        original.work_unit_id != handoff.attempt.work_unit_id
                        or original.spec_digest != handoff.attempt.spec_digest
                        or record.effect_key != key
                        or detail.get("manifest") != "sha256:" + digest(raw)
                        or subject.get("attempt_digest") != original.digest
                        or subject.get("spec_digest") != original.spec_digest
                        or (review_operation_id is None) != (detail.get("product_review_status") is None)
                    ):
                        raise IntakeRefused("recovery disposition differs from the original Attempt")
                    if detail.get("product_review_status") == "absent" and review_operation_id is not None:
                        review = store.operation(review_operation_id)
                        review_request = object_from(encode(object_from(review.request_json.encode())["request"]))
                        if review.status != "rejected" or review_request.get("subject") != subject:
                            raise IntakeRefused("review absence differs from the original subject")
                    reason = recovery
            if not findings and reason is None:
                raise IntakeRefused("substantive original remediation findings are unavailable")
            remediation_data = {
                "attempt": remediation,
                "rejection": result,
                "review_operation_id": review_operation_id,
                "findings": findings,
                **({} if reason is None else {"recovery_reason": reason}),
            }
        return encode(
            {
                "version": 1,
                "attempt": handoff.attempt.digest,
                "work_unit": handoff.attempt.work_unit_id,
                "approved": self.approved.proposal.payload,
                "inputs": [item.payload() for item in handoff.attempt.effective_inputs],
                "workspace": self.workspace.reference,
                "remediation": remediation_data,
                "identity_and_guarantees": (
                    "cooperative trusted-development; no hostile isolation or model measurement attested"
                ),
            }
        )

    def renew(
        self, command_key: str, handoff: OrdinaryHandoff, *, lease_seconds: int, expected_revision: int | None = None
    ) -> int:
        self._check_work(handoff.attempt.work_unit_id)
        return self.worker.renew(
            command_key, handoff.claim, lease_seconds=lease_seconds, expected_revision=expected_revision
        )

    def quiesce(
        self, handoff: OrdinaryHandoff, receipt: str | None = None, *, expected_revision: int | None = None
    ) -> None:
        if handoff.claim.mode is HandoffMode.PULL:
            self._check_work(check_sources=False)
            if receipt is None:
                raise IntakeRefused("explicit authenticated cooperative quiescence receipt required")
            self.worker.quiesce(handoff.claim, receipt, expected_revision=expected_revision)
        else:
            if receipt is not None:
                raise IntakeRefused("managed group completion cannot be asserted by a string")
            self.worker.witness(handoff.claim, "complete", expected_revision=expected_revision)

    def report(
        self, handoff: OrdinaryHandoff, *, cooperative_receipt: str | None = None, expected_revision: int | None = None
    ) -> str:
        return self._report(handoff, cooperative_receipt=cooperative_receipt, expected_revision=expected_revision)

    def _check_artifact_handoff(self, handoff: OrdinaryHandoff) -> None:
        attempt, claim = handoff.attempt, handoff.claim
        if (
            attempt != claim.attempt
            or claim.mode is not HandoffMode.PULL
            or attempt.program_id != self.approved.program.program_id
            or attempt.spec_digest != self.approved.program.spec.digest
            or attempt.workspace_reference != self.workspace.reference
            or self.application.store.load(attempt.program_id).attempt(attempt.attempt_id).spec != attempt
            or not self.application.store.find_ordinary_preparation(claim)
        ):
            raise IntakeRefused("exact artifact Program Attempt and cooperative claim required")

    def read_artifact_input(self, handoff: OrdinaryHandoff, name: str) -> bytes | DriverFact:
        plan = self.approved.proposal.artifact_plan
        if plan is None:
            raise IntakeRefused("artifact input resolution requires the tracker-free profile")
        self._check_artifact_handoff(handoff)
        self._check_work(check_sources=False)
        self.worker.check_current(handoff.claim)
        source = dict(plan.sources).get(name)
        if source is not None and any(
            item.name == name and item.reference == source.reference for item in handoff.attempt.effective_inputs
        ):
            value = self.application.artifact_source_cut(
                plan,
                handoff.attempt.work_unit_id,
                self.approved.expires_at,
                after_reads=lambda: self.workspace.restore(handoff.attempt),
            )[name]
        else:
            data: bytes | None = None

            def read_predecessor() -> None:
                nonlocal data
                data = cast(ArtifactWorkspace, self.workspace).read_artifact_input(handoff.attempt, name)

            self.application.artifact_source_cut(
                plan, handoff.attempt.work_unit_id, self.approved.expires_at, after_reads=read_predecessor
            )
            if data is None:
                raise IntakeRefused("exact predecessor bytes unavailable")
            value = data
        self.worker.check_current(handoff.claim)
        return value

    def pending_artifact(self, handoff: OrdinaryHandoff) -> bytes:
        self._check_artifact_handoff(handoff)
        return self.application.store.artifact(handoff.claim.operation_id, "pending-owner-candidate")

    def decide_artifact(
        self,
        owner: Principal,
        handoff: OrdinaryHandoff,
        decision: OwnerCandidateDecision,
    ) -> str:
        app, attempt = self.application, handoff.attempt
        if (
            owner != app.owner
            or owner.role != "owner"
            or self.approved.proposal.artifact_plan is None
            or type(decision) is not OwnerCandidateDecision
            or type(decision.key) is not str
            or not TOKEN.fullmatch(decision.key)
            or type(decision.expected_revision) is not int
            or type(decision.pending) is not str
            or not SHA256.fullmatch(decision.pending)
            or type(decision.accept) is not bool
            or type(decision.reason) is not str
            or not decision.reason.strip()
            or len(decision.reason) > 4096
        ):
            raise IntakeRefused("authenticated owner and bounded exact artifact decision required")
        self._check_artifact_handoff(handoff)
        if digest(self.pending_artifact(handoff)) != decision.pending:
            raise IntakeRefused("owner decision differs from the original pending candidate")
        for kind, result in (("acceptance", "accepted"), ("rejection", "rejected")):
            prior = app.store.find_operation(f"{kind}:{attempt.attempt_id}")
            if prior is not None:
                request = cast(dict[str, object], object_from(prior.request_json.encode())["request"])
                if request.get("owner_decision") != {"version": 1, "owner": owner.actor_id, **asdict(decision)}:
                    raise IntakeRefused("historical artifact decision is immutable")
                return result
        if not decision.accept:
            self._check_work(check_sources=False)
            return reject_pending_candidate(app.store, attempt, app.verification, decision)
        return self._report(handoff, expected_revision=decision.expected_revision, owner_decision=decision)

    @staticmethod
    def _artifact_recovery_reason(detail: dict[str, object]) -> str | None:
        status, reason = detail.get("product_review_status"), detail.get("reason")
        if status == "approved" and reason == "exact reviewed artifact custody lost":
            return "exact reviewed artifact custody lost"
        if status == "approved" and reason == "verification failed; bounded run paused":
            return "verification failed despite independent review approval"
        if status is None and reason == "exact artifact custody invalidated":
            return "exact artifact custody invalidated"
        if status in {None, "approved"} and reason == "exact artifact claim elapsed before disposition":
            return "exact artifact claim elapsed before disposition"
        if status == "absent" and reason == "original review delivery authoritatively absent; no automatic resend":
            return "original review delivery authoritatively absent; no automatic resend"
        return None

    def _recover_artifact_review(self, handoff: OrdinaryHandoff, program: Program) -> str | None:
        """Reconcile the original review before asking live producers for evidence again."""
        app, attempt = self.application, handoff.attempt
        if getattr(self.workspace, "artifact_binding", None) != app.artifact_binding:
            raise IntakeRefused("configured artifact custody differs from approved scope")
        retained = cast(ArtifactWorkspace, self.workspace).retained_candidate(attempt, handoff.claim)
        if retained is None:
            return None
        candidate, custody_manifest = retained
        result = CandidateResult(
            f"candidate:{attempt.attempt_id}",
            candidate,
            tuple((item.path, item.path) for item in candidate.artifacts.artifacts),
        )
        policy = app.verification.reference
        request = ProductReviewRequest(
            result,
            exact_subject(
                result, attempt.digest, attempt.spec_digest, policy.digest, None, None, None, custody_manifest
            ),
            attempt.attempt_id,
            program.attempt(attempt.attempt_id).actor_id,
            policy,
        )
        rejection = f"rejection:{attempt.attempt_id}"
        prior = app.store.find_operation(rejection)
        payload = None if prior is None else object_from(encode(object_from(prior.request_json.encode())["request"]))
        if payload is not None and payload.get("product_review_status") is None:
            if (
                prior is None
                or prior.effect_key != rejection
                or payload.get("review_operation_id") is not None
                or "owner_decision" in payload
            ):
                raise IntakeRefused("retained technical rejection differs from the original Attempt")
            self._finish_retained_artifact_rejection(handoff, program, request, payload.get("manifest"))
            return "rejected"
        operation = app.store.find_operation(product_review_operation_id(request))
        recovered = None
        if operation is not None and operation.attempts:
            if self.reviewer is None or app.review_binding is None:
                raise IntakeRefused("review recovery requires the original approved producer binding")
            recovered = dispatch_product_review(
                app.store,
                request,
                self.reviewer,
                now=app.store.work_decision_time(attempt.program_id),
                producer_binding=app.review_binding,
                reconcile_only=True,
            )
        status = None if recovered is None else recovered.status
        if status is ProductReviewStatus.UNKNOWN:
            return "review_unknown"
        try:
            self._check_work(check_sources=False)
        except ValueError:
            if recovered is not None:
                return "review_settled"  # Receipt only; no new Program disposition or authority.
            raise
        if (
            status is not None
            and status
            in {
                ProductReviewStatus.APPROVED,
                ProductReviewStatus.OWNER_DECISION_NEEDED,
                ProductReviewStatus.COMMENT,
                ProductReviewStatus.INVALID,
            }
            and payload is not None
            and payload.get("reason") == "verification failed; bounded run paused"
        ):
            if (
                prior is None
                or prior.effect_key != rejection
                or operation is None
                or payload.get("review_operation_id") != operation.operation_id
                or payload.get("product_review_status") != status
            ):
                raise IntakeRefused("retained rejection differs from the original review")
            self._finish_retained_artifact_rejection(handoff, program, request, payload.get("manifest"))
            return "rejected" if status is ProductReviewStatus.APPROVED else status.value
        custody_lost = status in {None, ProductReviewStatus.APPROVED} and (
            (payload is not None and self._artifact_recovery_reason(payload) is not None)
            or (
                program.attempt(attempt.attempt_id).status.value in {"executing", "finished"}
                and app.store.find_operation(f"acceptance:{attempt.attempt_id}") is None
                and app.store.find_artifact(handoff.claim.operation_id, "pending-owner-candidate") is None
                and cast(ArtifactWorkspace, self.workspace).retained_output_lost(attempt, handoff.claim)
            )
        )
        claim_elapsed = False
        if not custody_lost and status in {None, ProductReviewStatus.APPROVED} and prior is None:
            try:
                self.worker.check_current(handoff.claim)
            except ValueError as error:
                if str(error) == "work claim expired; resources remain quarantined":
                    claim_elapsed = True
                else:
                    raise
        escalation = status in {
            ProductReviewStatus.OWNER_DECISION_NEEDED,
            ProductReviewStatus.COMMENT,
            ProductReviewStatus.INVALID,
        }
        if (
            custody_lost
            or claim_elapsed
            or escalation
            or status in {ProductReviewStatus.ABSENT, ProductReviewStatus.CHANGES_REQUESTED}
        ):
            self._check_work(check_sources=False)
            if prior is None:
                if (
                    (custody_lost or claim_elapsed)
                    and operation is not None
                    and operation.status == "intent"
                    and not operation.attempts
                ):
                    app.store.record_work_settlement(
                        operation.operation_id, "exact-review-never-dispatched", expected_fence=0
                    )
                BudgetedChecks.settle_retained(
                    app.store,
                    attempt.attempt_id,
                    request.subject,
                    app.verification.checks,
                    retire_undispatched=custody_lost or claim_elapsed,
                )
                submitted = app.store.artifact(handoff.claim.operation_id, "ownership-candidate")
                self.control.check_rejected_candidate(handoff.claim, digest(submitted))
            if app.store.load(program.program_id).revision != program.revision:
                raise IntakeRefused("Program changed during review recovery")
            if (custody_lost or claim_elapsed) and program.attempt(attempt.attempt_id).status.value == "executing":
                program = app.store.admit(
                    program.program_id,
                    f"ordinary-finish:{attempt.attempt_id}",
                    FinishAttempt(program.revision, self.principal.actor_id, attempt.attempt_id),
                )
            receipt = None if recovered is None else recovered.receipt
            review_id = None if recovered is None else recovered.operation.operation_id
            changes = status is ProductReviewStatus.CHANGES_REQUESTED
            if (changes or ((custody_lost or claim_elapsed) and status is not None)) and (
                receipt is None or receipt.reviewer_id not in app.policy.evidence_producers
            ):
                raise IntakeRefused("recovered rejection lacks its approved review receipt")
            findings = () if receipt is None else receipt.findings
            data = manifest_bytes(asdict(RejectedResult(result, request.subject, (), findings)))
            reference = "sha256:" + digest(data)
            if prior is not None and payload is not None:
                old_reference = payload.get("manifest")
                if (
                    prior.effect_key != rejection
                    or payload.get("review_operation_id") != review_id
                    or payload.get("product_review_status") != status
                    or not isinstance(old_reference, str)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", old_reference)
                    or (not changes and old_reference != reference)
                ):
                    raise IntakeRefused("retained rejection intent differs from recovered review")
                if old_reference != reference:
                    self._finish_retained_artifact_rejection(handoff, program, request, old_reference)
                    return "rejected"
            else:
                app.store.finalize_artifact(handoff.claim.operation_id, "verification:" + reference[7:], data)
                app.store.intent(
                    rejection,
                    rejection,
                    {
                        "manifest": reference,
                        "product_review_status": status,
                        "reason": (
                            (
                                "exact artifact custody invalidated"
                                if status is None
                                else "exact reviewed artifact custody lost"
                            )
                            if custody_lost
                            else "exact artifact claim elapsed before disposition"
                            if claim_elapsed
                            else "original exact review requests changes"
                            if changes
                            else "original exact review disposition"
                            if escalation
                            else "original review delivery authoritatively absent; no automatic resend"
                        ),
                        "review_operation_id": review_id,
                    },
                )
            app.store.record_work_completion(handoff.claim.operation_id, reference)
            app.store.finalize_artifact(rejection, "rejected-result", data)
            if escalation and status is not None:
                return status.value
            return "rejected" if changes or custody_lost or claim_elapsed else "review_absent"
        return None

    def _finish_retained_artifact_rejection(
        self, handoff: OrdinaryHandoff, program: Program, request: ProductReviewRequest, reference: object
    ) -> None:
        app = self.application
        self._check_work(check_sources=False)
        if app.store.load(program.program_id).revision != program.revision:
            raise IntakeRefused("Program changed during rejection recovery")
        if not isinstance(reference, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", reference):
            raise IntakeRefused("retained rejection lacks a verification reference")
        data = app.store.artifact(handoff.claim.operation_id, "verification:" + reference[7:])
        original = object_from(data)
        if (
            reference != "sha256:" + digest(data)
            or original.get("subject") != object_from(manifest_bytes(asdict(request.subject)))
            or original.get("candidate") != object_from(manifest_bytes(asdict(request.candidate)))
            or "satisfaction" in original
        ):
            raise IntakeRefused("retained verification differs from the rejected subject")
        app.store.record_work_completion(handoff.claim.operation_id, reference)
        app.store.finalize_artifact(f"rejection:{handoff.attempt.attempt_id}", "rejected-result", data)

    def _report(
        self,
        handoff: OrdinaryHandoff,
        *,
        cooperative_receipt: str | None = None,
        expected_revision: int | None = None,
        owner_decision: OwnerCandidateDecision | None = None,
    ) -> str:
        app, attempt, claim = self.application, handoff.attempt, handoff.claim
        plan = self.approved.proposal.artifact_plan
        if plan is not None:
            self._check_artifact_handoff(handoff)
        historical = app.store.load(attempt.program_id)
        state = historical.state(attempt.work_unit_id)
        if historical.spec.digest == attempt.spec_digest and any(
            fact.reference_id == state.satisfaction_id and fact.source_attempt_id == attempt.attempt_id
            for fact in historical.satisfactions
        ):
            return "accepted"  # Historical read, not another acceptance or freshness renewal.
        rejection_id = f"rejection:{attempt.attempt_id}"
        rejected = app.store.find_artifact(rejection_id, "rejected-result")
        if rejected is not None:
            record = app.store.operation(rejection_id)
            request = cast(dict[str, object], object_from(record.request_json.encode()).get("request", {}))
            result = object_from(rejected)
            subject = result.get("subject")
            if (
                claim.attempt != attempt
                or historical.spec.digest != attempt.spec_digest
                or record.operation_id != rejection_id
                or (
                    not record.effect_key.startswith("artifact-owner-decision:")
                    if plan is not None and request.get("owner_decision") is not None
                    else record.effect_key != rejection_id
                )
                or request.get("manifest") != "sha256:" + digest(rejected)
                or type(subject) is not dict
                or cast(dict[str, object], subject).get("attempt_digest") != attempt.digest
                or cast(dict[str, object], subject).get("spec_digest") != attempt.spec_digest
            ):
                raise IntakeRefused("retained rejection differs from the original exact Attempt")
            status = request.get("product_review_status")
            if status == "absent":
                return "review_absent"
            if status in {"owner_decision_needed", "comment", "invalid"}:
                return cast(str, status)
            if plan is not None and status == "approved" and self._artifact_recovery_reason(request) is not None:
                remediation_context(
                    app.store, attempt.attempt_id
                )  # Verify the retained receipt, not the live producer.
                return "rejected"
            if status not in {None, "changes_requested"}:
                raise IntakeRefused("retained rejection has an unsupported review status")
            return "rejected"  # Historical read only; no fresh evidence or authority.
        if plan is not None:
            if expected_revision is not None and historical.revision != expected_revision:
                raise IntakeRefused("caller expected revision is stale")
            if owner_decision is None:
                if app.store.find_artifact(claim.operation_id, "pending-owner-candidate") is not None:
                    self._check_work(check_sources=False)
                    return "awaiting_owner_acceptance"  # A worker report cannot disposition an owner-pending candidate.
                recovery = self._recover_artifact_review(handoff, historical)
                if recovery is not None:
                    return recovery
        self._check_work(attempt.work_unit_id)
        if expected_revision is not None and app.store.load(attempt.program_id).revision != expected_revision:
            raise IntakeRefused("caller expected revision is stale")
        if cooperative_receipt is not None:
            self.quiesce(handoff, cooperative_receipt, expected_revision=expected_revision)
        # Changed bytes require a separate exact owner reconciliation call. A
        # worker report cannot silently attribute manual edits to its runtime.
        submitted = app.store.find_artifact(claim.operation_id, "ownership-candidate")
        if submitted is None:
            validate: Callable[[bytes], None] | None = (
                None
                if plan is None
                else lambda snapshot: cast(ArtifactWorkspace, self.workspace).validate_submission(attempt, snapshot)
            )
            self.worker.submit(claim, expected_revision=expected_revision, validate=validate)
        elif self.worker.observe(claim) != digest(submitted):
            raise IntakeRefused("workspace differs from the original submitted candidate")
        self.workspace.restore(attempt)
        candidate, collection = self.workspace.collect(attempt, claim)
        if isinstance(collection, ExternalCollection) != (plan is not None):
            raise IntakeRefused("collected evidence arm differs from approved Program profile")
        program = app.store.load(attempt.program_id)
        if expected_revision is not None and program.revision != expected_revision:
            raise IntakeRefused("caller expected revision changed during candidate collection")
        if program.attempt(attempt.attempt_id).status.value == "executing":
            program = app.store.admit(
                program.program_id,
                f"ordinary-finish:{attempt.attempt_id}",
                FinishAttempt(program.revision, self.principal.actor_id, attempt.attempt_id),
            )

        if (
            isinstance(collection, Collection)
            and submitted is not None
            and app.verification.reviewer_required
            and self.reviewer is not None
        ):
            result = CandidateResult(
                f"candidate:{attempt.attempt_id}",
                candidate,
                tuple(
                    (name, "candidate.patch") for name in sorted(program.spec.work_unit(attempt.work_unit_id).outputs)
                ),
            )
            subject = exact_subject(
                result,
                attempt.digest,
                program.spec.digest,
                app.verification.reference.digest,
                collection.repository,
                collection.base,
                collection.head,
                None,
            )
            request = ProductReviewRequest(
                result,
                subject,
                attempt.attempt_id,
                program.attempt(attempt.attempt_id).actor_id,
                app.verification.reference,
            )
            operation_id = product_review_operation_id(request)
            operations = app.store.operations(operation_id)
            if (
                len(operations) == 1
                and operations[0].operation_id == operation_id
                and operations[0].status in {"unknown", "dispatched"}
            ):

                def no_new_prompt(_operation: str, _lease: int) -> int:
                    raise IntakeRefused("review recovery may not dispatch a new native prompt")

                recovered = dispatch_product_review(
                    app.store,
                    request,
                    self.reviewer,
                    now=app.store.work_decision_time(attempt.program_id),
                    delivery=no_new_prompt,
                    producer_binding=app.review_binding,
                )
                if recovered.status is ProductReviewStatus.UNKNOWN:
                    return "review_unknown"

        def current() -> None:
            if isinstance(collection, ExternalCollection):
                self._check_work(check_sources=False)
                artifact_plan = cast(ArtifactPlan, plan)
                external = collection

                def recheck_custody() -> None:
                    self.control.candidate_subject(claim)
                    cast(ArtifactWorkspace, self.workspace).recheck_collection(attempt, external)

                app.artifact_source_cut(
                    artifact_plan, attempt.work_unit_id, self.approved.expires_at, after_reads=recheck_custody
                )
                return
            app.check(self.approved)
            self.control.candidate_subject(claim)

        guard = (
            nullcontext()
            if expected_revision is None
            else app.store.report_revision_guard(program.program_id, program.revision)
        )
        with guard:
            return receive_candidate(
                app.store,
                program,
                attempt.attempt_id,
                candidate,
                collection,
                app.verification,
                now=app.store.work_decision_time(attempt.program_id),
                clock=lambda: app.store.work_decision_time(attempt.program_id),
                artifact_path="candidate.patch",
                product_reviewer=self.reviewer,
                deadline=self.approved.expires_at,
                owner_required=plan is not None
                and next(stage.owner_acceptance for stage in plan.stages if stage.unit == attempt.work_unit_id),
                owner_decision=owner_decision,
                external_producers=None if plan is None else app.policy.evidence_producers,
                review_producer_binding=app.review_binding,
                current_subject=current,
                review_delivery=lambda operation, lease: self.control.dispatch(claim, operation, lease_seconds=lease),
                admitted_checks=collection.checks if isinstance(collection, Collection) else None,
            )
