# SPDX-License-Identifier: Apache-2.0
"""Exact-subject verification decisions made outside the worker boundary.

Callers must supply evidence from trusted, independently operated check producers;
this module validates their subjects and makes the acceptance decision, not their truth.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Protocol, TypeVar, cast

from creatidy_kernel.core.domain import (
    AttemptStatus,
    InputBinding,
    InvalidDomainValue,
    PolicyReference,
    Program,
    SatisfyWorkUnit,
    StaleRevision,
    TrustedSatisfaction,
    WorkUnitStatus,
)
from creatidy_kernel.core.execution import ArtifactManifest, Candidate
from creatidy_kernel.core.external_artifacts import EXTERNAL_REFERENCE, SHA256


def _required(value: str) -> None:
    if type(value) is not str or not value.strip():
        raise InvalidDomainValue("verification identifiers must be nonempty strings")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidDomainValue("duplicate candidate field")
        result[key] = value
    return result


@dataclass(frozen=True, slots=True)
class CandidateResult:
    candidate_id: str
    publication: Candidate
    outputs: tuple[tuple[str, str], ...]  # declared output name -> artifact path

    def __post_init__(self) -> None:
        _required(self.candidate_id)
        if type(self.publication) is not Candidate or type(self.outputs) is not tuple:
            raise InvalidDomainValue("candidate publication and outputs must be immutable")
        if any(type(item) is not tuple or len(item) != 2 for item in self.outputs):
            raise InvalidDomainValue("candidate outputs must be name/path pairs")
        for name, path in self.outputs:
            _required(name)
            _required(path)
        if len({name for name, _ in self.outputs}) != len(self.outputs):
            raise InvalidDomainValue("candidate output names must be unique")
        if len({path for _, path in self.outputs}) != len(self.outputs):
            raise InvalidDomainValue("candidate output artifacts must be unique")

    @property
    def digest(self) -> str:
        manifest = self.publication.artifacts
        payload = (
            self.candidate_id,
            self.publication.attempt_id,
            self.publication.spec_digest,
            manifest.workspace_key,
            sorted((item.path, item.digest) for item in manifest.artifacts),
            sorted(self.outputs),
        )
        return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def parse_candidate(data: str, manifest: ArtifactManifest) -> CandidateResult:
    """Strictly parse the untrusted proposal; never interpret a claimed verdict."""
    try:
        raw = cast(object, json.loads(data, object_pairs_hook=_unique_object))
    except (ValueError, TypeError) as exc:
        raise InvalidDomainValue("malformed candidate") from exc
    if type(raw) is not dict:
        raise InvalidDomainValue("candidate fields must match the versioned schema")
    fields = cast(dict[str, object], raw)
    if set(fields) != {"candidate_id", "attempt_id", "spec_digest", "outputs"}:
        raise InvalidDomainValue("candidate fields must match the versioned schema")
    outputs = fields["outputs"]
    if type(outputs) is not dict:
        raise InvalidDomainValue("candidate outputs must map names to artifact paths")
    output_fields = cast(dict[object, object], outputs)
    if any(type(k) is not str or type(v) is not str for k, v in output_fields.items()):
        raise InvalidDomainValue("candidate outputs must map names to artifact paths")
    for key in ("candidate_id", "attempt_id", "spec_digest"):
        _required(cast(str, fields[key]))
    if type(manifest) is not ArtifactManifest:
        raise InvalidDomainValue("trusted collected manifest required")
    return CandidateResult(
        cast(str, fields["candidate_id"]),
        Candidate(cast(str, fields["attempt_id"]), cast(str, fields["spec_digest"]), manifest),
        tuple(sorted(cast(dict[str, str], outputs).items())),
    )


@dataclass(frozen=True, slots=True)
class VerificationPolicy:
    reference: PolicyReference
    checks: tuple[str, ...]
    reviewer_required: bool = True

    def __post_init__(self) -> None:
        if type(self.reference) is not PolicyReference or type(self.checks) is not tuple or not self.checks:
            raise InvalidDomainValue("pinned policy and nonempty checks required")
        for check in self.checks:
            _required(check)
        if len(set(self.checks)) != len(self.checks) or type(self.reviewer_required) is not bool:
            raise InvalidDomainValue("checks must be unique and reviewer requirement explicit")


@dataclass(frozen=True, slots=True)
class EvidenceSubject:
    candidate_digest: str
    attempt_digest: str
    spec_digest: str
    policy_digest: str
    repository: str
    base_revision: str
    head_revision: str

    def __post_init__(self) -> None:
        for value in (
            self.candidate_digest,
            self.attempt_digest,
            self.spec_digest,
            self.policy_digest,
            self.repository,
            self.base_revision,
            self.head_revision,
        ):
            _required(value)


@dataclass(frozen=True, slots=True)
class ExternalEvidenceSubject:
    candidate_digest: str
    attempt_digest: str
    spec_digest: str
    policy_digest: str
    custody_manifest: str
    version: int = 1

    def __post_init__(self) -> None:
        _required(self.policy_digest)
        if (
            type(self.version) is not int
            or self.version != 1
            or not all(
                type(value) is str and SHA256.fullmatch(value)
                for value in (self.candidate_digest, self.attempt_digest, self.spec_digest, self.custody_manifest)
            )
        ):
            raise InvalidDomainValue("versioned exact external evidence subject required")


ExactSubject = EvidenceSubject | ExternalEvidenceSubject


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    check: str
    subject: ExactSubject
    producer: str
    tool_version: str
    artifact_reference: str
    observed_at: int
    fresh_until: int
    passed: bool
    reviewer_session: str | None = None

    def __post_init__(self) -> None:
        for value in (self.evidence_id, self.check, self.producer, self.tool_version, self.artifact_reference):
            _required(value)
        if (
            type(self.subject) not in (EvidenceSubject, ExternalEvidenceSubject)
            or type(self.observed_at) is not int
            or (type(self.fresh_until) is not int or self.fresh_until < self.observed_at)
            or type(self.passed) is not bool
        ):
            raise InvalidDomainValue("invalid evidence subject, time, or result")
        if self.reviewer_session is not None:
            _required(self.reviewer_session)


class ProductReviewVerdict(StrEnum):
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"
    COMMENT = "comment"
    OWNER_DECISION_NEEDED = "owner_decision_needed"


@dataclass(frozen=True, slots=True)
class ProductReviewRequest:
    """Cold review input assembled from immutable candidate evidence, not conversation state."""

    candidate: CandidateResult
    subject: ExactSubject
    author_attempt_id: str
    author_actor_id: str
    policy: PolicyReference

    def __post_init__(self) -> None:
        if (
            type(self.candidate) is not CandidateResult
            or type(self.subject) not in (EvidenceSubject, ExternalEvidenceSubject)
            or type(self.policy) is not PolicyReference
        ):
            raise InvalidDomainValue("review request requires trusted candidate, subject and policy")
        for value in (self.author_attempt_id, self.author_actor_id):
            _required(value)
        if self.candidate.digest != self.subject.candidate_digest:
            raise InvalidDomainValue("review request candidate differs from exact subject")
        if self.candidate.publication.spec_digest != self.subject.attempt_digest:
            raise InvalidDomainValue("review request Attempt digest differs from exact subject")
        if self.candidate.publication.attempt_id != self.author_attempt_id:
            raise InvalidDomainValue("review request author Attempt differs from candidate")
        if self.policy.digest != self.subject.policy_digest:
            raise InvalidDomainValue("review request policy differs from exact subject")

    @property
    def input_reference(self) -> str:
        return f"candidate:{self.candidate.digest}"

    @property
    def input_digest(self) -> str:
        payload = {
            "candidate_digest": self.candidate.digest,
            "policy": self.policy.payload(),
            "subject": (
                {
                    "attempt_digest": self.subject.attempt_digest,
                    "base_revision": self.subject.base_revision,
                    "candidate_digest": self.subject.candidate_digest,
                    "head_revision": self.subject.head_revision,
                    "policy_digest": self.subject.policy_digest,
                    "repository": self.subject.repository,
                    "spec_digest": self.subject.spec_digest,
                }
                if isinstance(self.subject, EvidenceSubject)
                else asdict(self.subject)
            ),
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class ProductReviewReceipt:
    """Substantive reviewer result, distinct from any forge/platform review state."""

    review_id: str
    request_digest: str
    subject: ExactSubject
    reviewer_id: str
    reviewer_session: str
    verdict: ProductReviewVerdict
    findings: tuple[Finding, ...]
    observed_at: int
    fresh_until: int
    owner_decision_reference: str | None = None
    owner_decision_reason: str | None = None
    owner_decision_options: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value in (self.review_id, self.request_digest, self.reviewer_id, self.reviewer_session):
            _required(value)
        if (
            type(self.subject) not in (EvidenceSubject, ExternalEvidenceSubject)
            or type(self.verdict) is not ProductReviewVerdict
            or type(self.findings) is not tuple
            or any(type(item) is not Finding or item.subject != self.subject for item in self.findings)
            or type(self.observed_at) is not int
            or type(self.fresh_until) is not int
            or self.fresh_until < self.observed_at
        ):
            raise InvalidDomainValue("invalid product review receipt")
        if self.verdict is ProductReviewVerdict.APPROVE and self.findings:
            raise InvalidDomainValue("approved product review cannot contain findings")
        if self.verdict is ProductReviewVerdict.REQUEST_CHANGES and not self.findings:
            raise InvalidDomainValue("change-request review must retain actionable findings")
        for value in (self.owner_decision_reference, self.owner_decision_reason):
            if value is not None:
                _required(value)
        if self.verdict is ProductReviewVerdict.OWNER_DECISION_NEEDED:
            if (
                self.findings
                or self.owner_decision_reference is None
                or self.owner_decision_reason is None
                or type(self.owner_decision_options) is not tuple
                or len(self.owner_decision_options) not in (2, 3)
                or any(type(item) is not str or not item.strip() for item in self.owner_decision_options)
                or len(set(self.owner_decision_options)) != len(self.owner_decision_options)
            ):
                raise InvalidDomainValue("owner decision requires a distinct reference, reason and concrete options")
        elif (
            self.owner_decision_reference is not None
            or self.owner_decision_reason is not None
            or self.owner_decision_options
        ):
            raise InvalidDomainValue("owner-decision details cannot be merged into a software review verdict")


def product_review_matches_request(request: ProductReviewRequest, receipt: ProductReviewReceipt) -> bool:
    if (
        type(request) is not ProductReviewRequest
        or type(receipt) is not ProductReviewReceipt
        or receipt.subject != request.subject
        or receipt.request_digest != request.input_digest
        or receipt.reviewer_id == request.author_actor_id
        or receipt.reviewer_session == request.author_attempt_id
    ):
        return False
    return True


def validate_product_review(request: ProductReviewRequest, receipt: ProductReviewReceipt) -> Evidence | None:
    """Accept only a fresh, exact-subject receipt from an independent cold session."""
    if not product_review_matches_request(request, receipt) or receipt.verdict is not ProductReviewVerdict.APPROVE:
        return None
    return Evidence(
        receipt.review_id,
        "independent_review",
        receipt.subject,
        receipt.reviewer_id,
        "product-review:v1",
        request.input_reference,
        receipt.observed_at,
        receipt.fresh_until,
        True,
        receipt.reviewer_session,
    )


class CheckProducer(Protocol):
    def check(self, name: str, subject: EvidenceSubject) -> Evidence | None: ...


_Subject = TypeVar("_Subject", bound=ExactSubject, contravariant=True)


class ExactChecks(Protocol[_Subject]):
    def check(self, name: str, subject: _Subject) -> Evidence | None: ...


@dataclass(frozen=True, slots=True)
class Finding:
    finding_id: str
    fingerprint: str
    subject: ExactSubject
    reason: str


@dataclass(frozen=True, slots=True)
class AcceptedResult:
    candidate: CandidateResult
    subject: ExactSubject
    evidence: tuple[Evidence, ...]
    policy: PolicyReference
    satisfaction: TrustedSatisfaction


@dataclass(frozen=True, slots=True)
class RejectedResult:
    candidate: CandidateResult
    subject: ExactSubject
    evidence: tuple[Evidence, ...]
    findings: tuple[Finding, ...]


def verify_candidate(
    program: Program,
    candidate: CandidateResult,
    collected: ArtifactManifest,
    policy: VerificationPolicy,
    producer: CheckProducer | ExactChecks[ExternalEvidenceSubject] | ExactChecks[ExactSubject],
    *,
    repository: str | None = None,
    base_revision: str | None = None,
    head_revision: str | None = None,
    custody_manifest: str | None = None,
    verifier_id: str,
    reference_id: str,
    now: int,
    clock: Callable[[], int] | None = None,
    allowed_producers: frozenset[str] | None = None,
) -> AcceptedResult | RejectedResult:
    """Run required trusted checks; only matching fresh evidence permits satisfaction."""
    if type(program) is not Program or type(candidate) is not CandidateResult or type(policy) is not VerificationPolicy:
        raise InvalidDomainValue("trusted Program, candidate and policy required")
    if type(collected) is not ArtifactManifest or type(now) is not int:
        raise InvalidDomainValue("trusted collection and observation time required")
    for value in (verifier_id, reference_id):
        _required(value)
    attempt = program.attempt(candidate.publication.attempt_id)
    spec = attempt.spec
    unit = program.spec.work_unit(spec.work_unit_id)
    if (
        program.state(unit.id).status is not WorkUnitStatus.READY
        or any(item.source_attempt_id == spec.attempt_id for item in program.satisfactions)
        or attempt.status is not AttemptStatus.FINISHED
        or spec.spec_digest != program.spec.digest
        or (spec.spec_revision != program.spec.revision)
    ):
        raise StaleRevision("verification requires a finished Attempt against current approved intent")
    if candidate.publication.spec_digest != spec.digest or collected != candidate.publication.artifacts:
        raise StaleRevision("candidate Attempt or collected artifact subject differs")
    if (unit.acceptance_policy_reference is not None and policy.reference != unit.acceptance_policy_reference) or (
        policy.reference not in program.spec.policy_references and policy.reference != unit.acceptance_policy_reference
    ):
        raise StaleRevision("verification policy is not pinned in current approved intent")
    if not set((*program.spec.acceptance_criteria, *unit.acceptance_criteria)).issubset(policy.checks):
        raise InvalidDomainValue("trusted checks must cover approved acceptance criteria")
    if verifier_id not in program.spec.authority.trusted_satisfaction_issuers or verifier_id == attempt.actor_id:
        raise InvalidDomainValue("worker cannot issue trusted acceptance")
    artifacts = collected.artifacts
    if collected.workspace_key != spec.workspace_reference or len({item.path for item in artifacts}) != len(artifacts):
        raise InvalidDomainValue("collected artifacts do not identify a unique Attempt workspace")
    if frozenset(name for name, _ in candidate.outputs) != unit.outputs:
        raise InvalidDomainValue("candidate must bind exactly declared output names")
    by_path = {item.path: item for item in artifacts}
    if any(path not in by_path for _, path in candidate.outputs):
        raise InvalidDomainValue("candidate output is absent from collected artifacts")
    subject = exact_subject(
        candidate,
        spec.digest,
        program.spec.digest,
        policy.reference.digest,
        repository,
        base_revision,
        head_revision,
        custody_manifest,
    )
    required = (*policy.checks, *(("independent_review",) if policy.reviewer_required else ()))
    if len(set(required)) != len(required):
        raise InvalidDomainValue("independent review check cannot duplicate deterministic checks")
    # A producer may execute candidate code. Validate each prerequisite before
    # asking it for the next check; absent observations are not failure receipts.
    observations: list[Evidence | None] = []
    evidence_ids: set[str] = set()
    for name in required:
        decision_time = clock() if clock is not None else now
        if type(decision_time) is not int:
            raise InvalidDomainValue("trusted decision time required")
        if any(
            type(previous) is not Evidence or not previous.observed_at <= decision_time <= previous.fresh_until
            for previous in observations
        ):
            break
        item = cast(ExactChecks[ExactSubject], producer).check(name, subject)
        if type(item) is Evidence:
            if item.evidence_id in evidence_ids:
                raise InvalidDomainValue("duplicate evidence IDs")
            evidence_ids.add(item.evidence_id)
        observations.append(item)
        decision_time = clock() if clock is not None else now
        if type(decision_time) is not int:
            raise InvalidDomainValue("trusted decision time required")
        if not (
            type(item) is Evidence
            and item.check == name
            and item.subject == subject
            and item.producer != attempt.actor_id
            and (allowed_producers is None or item.producer in allowed_producers)
            and item.observed_at <= decision_time <= item.fresh_until
            and item.passed
            and (
                name != "independent_review"
                or (
                    item.reviewer_session is not None
                    and item.reviewer_session != spec.attempt_id
                    and item.producer != verifier_id
                )
            )
        ):
            break
    if clock is not None:
        now = clock()
        if type(now) is not int:
            raise InvalidDomainValue("trusted decision time required")
    evidence = tuple(item for item in observations if type(item) is Evidence)
    findings: list[Finding] = []
    for index, name in enumerate(required):
        item = observations[index] if index < len(observations) else None
        valid = (
            type(item) is Evidence
            and item.check == name
            and item.subject == subject
            and item.producer != attempt.actor_id
            and (allowed_producers is None or item.producer in allowed_producers)
            and item.observed_at <= now <= item.fresh_until
            and (
                name != "independent_review"
                or (
                    item.reviewer_session is not None
                    and item.reviewer_session != spec.attempt_id
                    and item.producer != verifier_id
                )
            )
        )
        if not valid or not isinstance(item, Evidence) or not item.passed:
            findings.append(
                Finding(
                    f"{candidate.candidate_id}:{name}",
                    name,
                    subject,
                    "not run: prerequisite rejected"
                    if index >= len(observations)
                    else "missing, stale, mismatched or failing trusted evidence",
                )
            )
    if findings:
        return RejectedResult(candidate, subject, evidence, tuple(findings))
    prefix = EXTERNAL_REFERENCE if custody_manifest is not None else "artifact:"
    outputs = tuple(InputBinding(name, prefix + by_path[path].digest) for name, path in candidate.outputs)
    fact = TrustedSatisfaction(
        reference_id,
        program.program_id,
        unit.id,
        program.spec.revision,
        program.spec.digest,
        program.spec.work_unit_applicability_fingerprint(unit.id),
        verifier_id,
        spec.attempt_id,
        outputs,
    )
    return AcceptedResult(candidate, subject, evidence, policy.reference, fact)


def exact_subject(
    candidate: CandidateResult,
    attempt: str,
    spec: str,
    policy: str,
    repository: str | None,
    base: str | None,
    head: str | None,
    custody_manifest: str | None,
) -> ExactSubject:
    if custody_manifest is not None:
        if any(item is not None for item in (repository, base, head)):
            raise InvalidDomainValue("artifact evidence cannot carry Git fields")
        return ExternalEvidenceSubject(candidate.digest, attempt, spec, policy, custody_manifest)
    if repository is None or base is None or head is None:
        raise InvalidDomainValue("Git evidence requires repository, base and head")
    return EvidenceSubject(candidate.digest, attempt, spec, policy, repository, base, head)


def admit_accepted(
    program: Program,
    result: AcceptedResult,
    collected: ArtifactManifest,
    policy: VerificationPolicy,
    *,
    repository: str | None = None,
    base_revision: str | None = None,
    head_revision: str | None = None,
    custody_manifest: str | None = None,
    now: int,
) -> Program:
    """Recheck current subjects and all evidence before applying a trusted fact."""
    if (
        type(result) is not AcceptedResult
        or result.satisfaction.source_attempt_id != result.candidate.publication.attempt_id
    ):
        raise InvalidDomainValue("verified accepted result required")
    if result.policy != policy.reference:
        raise StaleRevision("pinned acceptance policy changed")

    class RecordedChecks:
        def check(self, name: str, subject: ExactSubject) -> Evidence | None:
            del subject
            return next((item for item in result.evidence if item.check == name), None)

    checked = verify_candidate(
        program,
        result.candidate,
        collected,
        policy,
        RecordedChecks(),
        repository=repository,
        base_revision=base_revision,
        head_revision=head_revision,
        custody_manifest=custody_manifest,
        verifier_id=result.satisfaction.issuer_id,
        reference_id=result.satisfaction.reference_id,
        now=now,
    )
    if checked != result:
        raise StaleRevision("accepted result lacks current exact-subject evidence")
    return program.apply(SatisfyWorkUnit(program.revision, result.satisfaction.issuer_id, result.satisfaction))


class RemediationStatus(StrEnum):
    RETRY = "retry"
    PAUSE = "pause"
    HUMAN_GATE = "human_gate"


@dataclass(frozen=True, slots=True)
class RemediationDecision:
    status: RemediationStatus
    reason: str
    used: int
    progress: bool
    oscillation: bool


def assess_remediation(
    history: tuple[RejectedResult, ...],
    *,
    max_changes: int,
    used: int,
    authorized: bool,
    owner_decision_required: bool = False,
) -> RemediationDecision:
    """Track finding fingerprints across changed subjects without erasing old findings."""
    if not history or type(max_changes) is not int or type(used) is not int or used < 0 or max_changes < 0:
        raise InvalidDomainValue("finite remediation history and budget required")
    if type(authorized) is not bool or type(owner_decision_required) is not bool:
        raise InvalidDomainValue("authority distinctions must be explicit")
    sets = [frozenset(item.fingerprint for item in result.findings) for result in history]
    progress = len(sets) == 1 or bool(sets[-2] - sets[-1])
    oscillation = len(sets) > 2 and sets[-1] in sets[:-2]
    if owner_decision_required:
        return RemediationDecision(
            RemediationStatus.HUMAN_GATE, "new owner authority required", used, progress, oscillation
        )
    if not authorized or used >= max_changes:
        return RemediationDecision(
            RemediationStatus.PAUSE, "no authorized remediation budget", used, progress, oscillation
        )
    return RemediationDecision(
        RemediationStatus.RETRY,
        "oscillation diagnosed" if oscillation else "bounded retry",
        used + 1,
        progress,
        oscillation,
    )
