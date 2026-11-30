# SPDX-License-Identifier: Apache-2.0
"""Installed SDK journey with an external synthetic producer, custody and reviewer."""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

from creatidy_kernel.adapters.artifact_workspace import (
    DescriptorWorkspace,
    LocalArtifactCustody,
    OrdinaryArtifactWorkspace,
)
from creatidy_kernel.adapters.driver_http import DriverHTTP
from creatidy_kernel.adapters.local_context import LocalDocumentKnowledge
from creatidy_kernel.adapters.project_drivers import ConfluenceKnowledge
from creatidy_kernel.adapters.sqlite_store import OperationConflict, SQLiteProgramStore
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import AttemptSpec, AuthorityEnvelope, BudgetPolicy, DomainAction, PolicyReference
from creatidy_kernel.core.drivers import DriverBinding, DriverFact, DriverSubject
from creatidy_kernel.core.execution import OperationKey
from creatidy_kernel.core.external_artifacts import ExternalArtifact
from creatidy_kernel.core.intake import IntakeRefused, OwnerPolicy, digest, encode, object_from
from creatidy_kernel.core.ordinary import ArtifactPlan, ArtifactStage
from creatidy_kernel.core.outcomes import Provenance, UsageObservation
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE, HandoffMode, OwnershipConflict
from creatidy_kernel.core.verification import (
    Evidence,
    ExternalEvidenceSubject,
    Finding,
    ProductReviewReceipt,
    ProductReviewRequest,
    ProductReviewVerdict,
    VerificationPolicy,
)
from creatidy_kernel.core.work_budget import WorkBudgetPolicy, WorkKind
from creatidy_kernel.ports.application import ExternalCollection, OwnerCandidateDecision
from creatidy_kernel.ports.drivers import Knowledge
from creatidy_kernel.ports.ordinary import OrdinaryHandoff, OrdinaryProgram, OrdinaryWorkClient
from creatidy_kernel.ports.outcome_export import PRIVATE_METADATA, export_private_outcome
from creatidy_kernel.ports.ownership import WorkOwnership
from creatidy_kernel.ports.verification import ReviewLookup, ReviewLookupStatus, ReviewProducerBinding

pytest_plugins = ["test_sqlite_store"]

OWNER = Principal("owner", "owner")
WORKER = Principal("worker", "worker")
PROFILE = encode(
    {"harness": "kilo-pull", "provider": None, "model": None, "effort": None, "trust": "trusted_development"}
)
REVIEW_BINDING = ReviewProducerBinding("cold-reviewer", "1", "fixture-project")


class Review:
    def __init__(
        self, deadline: int, clock: Callable[[], int], binding: ReviewProducerBinding = REVIEW_BINDING
    ) -> None:
        self.authority_deadline = deadline
        self.clock = clock
        self.binding = binding
        self.calls = 0
        self.lookups = 0
        self.unknown = False
        self.reject_first_report = True
        self.escalate = False
        self.before_reply: Callable[[], None] = lambda: None
        self.result: ProductReviewReceipt | None = None

    def dispatch(self, operation: OperationKey, request: ProductReviewRequest, *, fence: int) -> ProductReviewReceipt:
        assert fence > 0 and isinstance(request.subject, ExternalEvidenceSubject)
        self.calls += 1
        rejected = any(artifact.path == "report" for artifact in request.candidate.publication.artifacts.artifacts)
        changes = self.reject_first_report and rejected and self.calls == 2
        self.result = ProductReviewReceipt(
            operation.operation_id,
            request.input_digest,
            request.subject,
            "cold-reviewer",
            f"cold-{self.calls}",
            ProductReviewVerdict.OWNER_DECISION_NEEDED
            if self.escalate
            else ProductReviewVerdict.REQUEST_CHANGES
            if changes
            else ProductReviewVerdict.APPROVE,
            (Finding("report-format", "report-format", request.subject, "Use the approved report format"),)
            if changes
            else (),
            self.clock(),
            self.authority_deadline,
            owner_decision_reference="fixture-escalation" if self.escalate else None,
            owner_decision_reason="Synthetic scope choice" if self.escalate else None,
            owner_decision_options=("Retain current scope", "Withdraw candidate") if self.escalate else (),
        )
        if self.unknown:
            raise TimeoutError("synthetic lost reply")
        self.before_reply()
        return self.result

    def reconcile(self, operation: OperationKey, request_digest: str) -> ReviewLookup:
        self.lookups += 1
        result = self.result
        if (
            self.unknown
            or operation.request_digest != request_digest
            or (result is not None and result.review_id != operation.operation_id)
        ):
            return ReviewLookup(ReviewLookupStatus.UNKNOWN)
        if result is None:
            return ReviewLookup(ReviewLookupStatus.ABSENT)
        return ReviewLookup(ReviewLookupStatus.FOUND, result)


def _publish(root: Path, data: bytes) -> ExternalArtifact:
    descriptor = ExternalArtifact("fixture-custody", digest(data), len(data))
    path = root / descriptor.locator
    path.write_bytes(data)
    path.chmod(0o444)
    return descriptor


def _submit(client: OrdinaryWorkClient, handoff: OrdinaryHandoff, name: str, output: ExternalArtifact) -> None:
    (Path(client.workspace.reference) / "external-outputs.json").write_bytes(
        encode(
            {
                "version": 1,
                "attempt": handoff.attempt.digest,
                "outputs": {name: output.payload},
            }
        )
    )


def _settle(client: OrdinaryWorkClient, handoff: OrdinaryHandoff, receipt: str) -> str:
    client.quiesce(handoff, receipt)
    subject = client.control.observe(handoff.claim)
    client.control.reconcile(handoff.claim, subject, evidence="synthetic exact descriptor attribution")
    return client.report(handoff)


@pytest.mark.parametrize(
    "scenario",
    [
        "journey",
        "invalid-domain-content",
        "lost-review-and-custody",
        "lost-approval-and-custody",
        "approved-integrity-mismatch",
        "unreviewed-custody-loss",
        "unreviewed-first-collection-loss",
        "unreviewed-verification-loss",
        "unreviewed-check-settlement-loss",
        "unreviewed-missing-check-result",
        "unreviewed-root-outage",
        "unreviewed-directory-outage",
        "unreviewed-directory-replaced",
        "unreviewed-expired-before-check-dispatch",
        "unreviewed-before-check-dispatch",
        "unreviewed-wrong-output",
        "expired-during-review",
        "expired-during-acceptance-preflight",
        "source-expired-during-acceptance-preflight",
        "source-policy-expired-during-acceptance-preflight",
        "source-expired-during-preparation-preflight",
        "source-expired-during-start-preflight",
        "absent-review",
        "amended-review-recovery",
        "amended-undispatched-review",
        "cold-custody-review-recovery",
        "cold-knowledge-review-recovery",
        "stopped-before-review-dispatch",
        "historical",
        "unapproved-checker",
        "changed-producers",
        "changed-root",
        "changed-custody-scope",
        "interrupted-owner-acceptance",
        "interrupted-owner-rejection",
        "owner-pending-report-after-expiry",
        "interrupted-technical-completion",
        "interrupted-rejection",
        "interrupted-owner-escalation",
        "lost-owner-escalation-reply",
        "lost-rejection-after-claim-expiry",
        "lost-rejection-after-program-expiry",
        "before-review-dispatch",
        "order-only-predecessor",
        "interrupted-technical-rejection",
    ],
)
def test_tracker_free_artifact_program(sqlite_tmp_path: Path, scenario: str, monkeypatch: pytest.MonkeyPatch) -> None:
    invalid_dataset = scenario in {"invalid-domain-content", "interrupted-technical-completion"}
    unreviewed_loss = scenario.startswith("unreviewed-")
    root = sqlite_tmp_path
    source_root, custody_root, workspaces = (root / name for name in ("sources", "custody", "workspaces"))
    for directory in (source_root, custody_root, workspaces):
        directory.mkdir(mode=0o700)
    (custody_root / "sha256").mkdir()
    source = source_root / "readings.json"
    source.write_bytes(b"[11,13,18]")
    settings = source_root / "settings.json"
    settings.write_bytes(b'{"version":1}')
    selected = DriverSubject(
        DriverBinding(
            "knowledge", "local-documents", "1", "https://knowledge.example", "t", "n", "file-snapshot-v1", "read"
        ),
        "document",
        source.name,
        "sha256:" + digest(source.read_bytes()),
    )
    now = 100
    deadline = now + 300
    can_read = True
    custody_available = True
    slow_second_source = False
    settings_reads_until_withdrawal: int | None = None
    evidence_until = deadline

    def clock() -> int:
        return now

    def boot_clock() -> BootClockReading:
        return BootClockReading(now, now * 1_000_000_000, "synthetic-original-boot")

    class DelayedKnowledge(LocalDocumentKnowledge):
        def content(self, key: str, revision: str) -> DriverFact:
            nonlocal now, custody_available, settings_reads_until_withdrawal
            if key == settings.name:
                if slow_second_source:
                    now += self.ttl + 1
                if settings_reads_until_withdrawal is not None:
                    settings_reads_until_withdrawal -= 1
                    if settings_reads_until_withdrawal == 0:
                        custody_available = False
            return super().content(key, revision)

    knowledge = DelayedKnowledge(selected.binding, source_root, clock, lambda _subject, _now: can_read)
    withdrawn_locators: set[str] = set()
    custody = LocalArtifactCustody(
        custody_root,
        "fixture-custody",
        lambda item: can_read and custody_available and item.locator not in withdrawn_locators,
        digest_prefixes=("0",) if scenario == "changed-custody-scope" else ("",),
    )
    plan = ArtifactPlan(
        (
            ArtifactStage("dataset", "Aggregate pinned readings", (), ("readings", "settings"), ("dataset",), True),
            ArtifactStage(
                "report",
                "Summarize the accepted dataset",
                ("dataset",),
                () if scenario == "order-only-predecessor" else ("dataset",),
                ("report",),
                True,
            ),
            ArtifactStage(
                "image",
                "Render the accepted report",
                ("dataset", "report"),
                ("dataset", "readings", "report"),
                ("image",),
                False,
            ),
            ArtifactStage("unrelated", "Produce an independent note", (), (), ("note",), False),
        ),
        (
            ("readings", selected),
            ("settings", replace(selected, key=settings.name, revision="sha256:" + digest(settings.read_bytes()))),
        ),
    )
    ref = PolicyReference("fixture-external", "1", digest(b"fixture-policy-v1"))
    single_slot = scenario.startswith("interrupted-owner-") or scenario in {
        "unreviewed-first-collection-loss",
        "owner-pending-report-after-expiry",
        "interrupted-technical-completion",
        "lost-owner-escalation-reply",
        "lost-rejection-after-claim-expiry",
        "before-review-dispatch",
        "unreviewed-before-check-dispatch",
        "unreviewed-expired-before-check-dispatch",
        "unreviewed-missing-check-result",
    }
    work = WorkBudgetPolicy(tuple((kind, 16) for kind in WorkKind), 1 if single_slot else 8, 4_000_000)
    source_policy_age = 10 if scenario == "source-policy-expired-during-acceptance-preflight" else 100
    policy = OwnerPolicy(
        ref,
        BudgetPolicy(8, 4),
        AuthorityEnvelope(
            OWNER.actor_id,
            frozenset(DomainAction),
            8,
            frozenset({"verifier"}),
            frozenset({WORKER.actor_id}),
        ),
        frozenset({"external-outputs.json"}),
        frozenset(),
        frozenset(),
        frozenset({"schema-v1"}),
        frozenset({"fixture-checker", "artifact-custody", "cold-reviewer"}),
        source_policy_age,
        work_budget=work,
        project_budget=work,
        project_id="fixture-project",
    )
    review = Review(deadline, clock)
    checks_seen: list[ExternalEvidenceSubject] = []

    def valid_output(name: str, data: bytes) -> bool:
        if name == "dataset":
            try:
                obj = object_from(data)
            except ValueError:
                return False
            return set(obj) == {"type", "sum"} and obj["type"] == "synthetic-dataset" and type(obj["sum"]) is int
        if name == "report":
            header = b"# Synthetic report\n\nSum: "
            return data.startswith(header) and data.endswith(b"\n") and data[len(header) : -1].isdigit()
        if name == "image":
            tokens = data.split()
            return tokens[:3] == [b"P1", b"2", b"2"] and len(tokens) == 7 and set(tokens[3:]) <= {b"0", b"1"}
        return name == "note" and data.startswith(b"Independent ")

    def verify(name: str, subject: ExternalEvidenceSubject, outputs: Mapping[str, bytes]) -> Evidence:
        assert name == "schema-v1" and outputs
        checks_seen.append(subject)
        return Evidence(
            f"schema:{subject.candidate_digest}",
            name,
            subject,
            "unapproved-checker" if scenario == "unapproved-checker" else "fixture-checker",
            "1",
            f"fixture:{subject.custody_manifest}",
            clock(),
            evidence_until,
            all(valid_output(output, data) for output, data in outputs.items()),
        )

    db = root / "state.db"

    def setup(
        store: SQLiteProgramStore,
        name: str,
        *,
        create: bool = True,
        owner_policy: OwnerPolicy = policy,
        source_producer: Knowledge | None = None,
        custody_override: LocalArtifactCustody | None = None,
    ) -> tuple[OrdinaryProgram, OrdinaryArtifactWorkspace, WorkOwnership, WorkOwnership]:
        owned = DescriptorWorkspace(workspaces, name, create=create)
        workspace = OrdinaryArtifactWorkspace(store, owned, custody_override or custody, deadline, "schema-v1", verify)
        app = OrdinaryProgram(
            store,
            None,
            None,
            OWNER,
            owner_policy,
            VerificationPolicy(ref, ("artifact_integrity", "schema-v1"), not unreviewed_loss),
            clock,
            execution_profile=PROFILE,
            artifact_binding=workspace.artifact_binding,
            knowledge=knowledge if source_producer is None else source_producer,
            review_binding=None if unreviewed_loss else REVIEW_BINDING,
        )
        worker = WorkOwnership(store, WORKER, owned, mode=HandoffMode.PULL, profile=COOPERATIVE_PROFILE)
        control = WorkOwnership(store, OWNER, owned, mode=HandoffMode.PULL, profile=COOPERATIVE_PROFILE)
        return app, workspace, worker, control

    def bind(
        store: SQLiteProgramStore, name: str, *, create: bool = True, approval: str = "fixture-go"
    ) -> OrdinaryWorkClient:
        app, workspace, worker, control = setup(store, name, create=create)
        return app.client(
            app.recover(approval),
            WORKER,
            workspace,
            worker,
            control,
            review if app.verification.reviewer_required else None,
        )

    def release_and_admit(store: SQLiteProgramStore, client: OrdinaryWorkClient, handoff: OrdinaryHandoff) -> None:
        client.control.release(handoff.claim, evidence="original claim settled after reopen")
        fresh = bind(store, "after-reopen")
        assert (
            fresh.request("after-reopen", work_unit="unrelated", lease_seconds=20).attempt.work_unit_id == "unrelated"
        )

    def interrupt_completion(operation: str, evidence: str) -> None:
        raise RuntimeError(f"synthetic interruption before outer completion: {operation}, {evidence}")

    def decision(
        store: SQLiteProgramStore, client: OrdinaryWorkClient, handoff: OrdinaryHandoff, key: str, accept: bool
    ) -> OwnerCandidateDecision:
        return OwnerCandidateDecision(
            key,
            store.load("sensor").revision,
            digest(client.pending_artifact(handoff)),
            accept,
            "Exact synthetic revision decision",
        )

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        app, workspace, worker, control = setup(store, "make-dataset")
        if scenario == "historical":
            binding = replace(selected.binding, implementation="confluence-cloud", api_version="2")
            http = DriverHTTP(binding, "/wiki/api/v2/pages")

            def page(method: str, path: str) -> tuple[int, object, dict[str, str]]:
                assert method == "GET"
                old = path.endswith("&version=1")
                return (
                    200,
                    {
                        "id": "42",
                        "spaceId": binding.namespace,
                        "status": "historical" if old else "current",
                        "version": {"number": 1 if old else 2},
                        "title": "Synthetic plan",
                        "body": {"storage": {"representation": "storage", "value": "Original" if old else "New"}},
                    },
                    {},
                )

            monkeypatch.setattr(http, "request", page)
            confluence = ConfluenceKnowledge(http, clock)
            historical = confluence.content("42", "1")
            historical.require_current(clock())  # Fresh retrieval and readable history do not prove applicability.
            assert historical.complete and historical.subject.revision == "1"
            assert object_from(historical.native)["status"] == "historical"
            historical_app, _, _, _ = setup(store, "historical-source", source_producer=confluence)
            pinned_plan = replace(plan, sources=tuple((name, historical.subject) for name, _ in plan.sources))
            proposal = historical_app.propose_artifacts("sensor", "Synthetic sensor summary", pinned_plan)
            with pytest.raises(IntakeRefused, match="current applicability"):
                historical_app.approve(proposal, decision_id="fixture-go", expires_at=deadline)
            assert store.find_operation("ordinary-program:approval:fixture-go") is None
            return
        proposal = app.propose_artifacts("sensor", "Synthetic sensor summary", plan)
        approved = app.approve(proposal, decision_id="fixture-go", expires_at=deadline)
        app.activate(approved)
        managed = WorkOwnership(
            store,
            WORKER,
            DescriptorWorkspace(workspaces, "make-dataset"),
            mode=HandoffMode.MANAGED,
            profile="unsupported",
        )
        with pytest.raises(IntakeRefused, match="managed push unavailable"):
            app.client(approved, WORKER, workspace, managed, control, review)
        client = app.client(
            approved, WORKER, workspace, worker, control, review if app.verification.reviewer_required else None
        )
        slow_second_source = True
        with pytest.raises(ValueError, match="external fact unavailable or stale"):
            client.request("expired-cut", lease_seconds=100, work_unit="dataset")
        assert not store.load("sensor").attempts
        slow_second_source = False
        dataset_work = client.request("dataset", lease_seconds=100, work_unit="dataset")
        assert client.start(dataset_work) is None
        pinned = client.read_artifact_input(dataset_work, "readings")
        assert isinstance(pinned, DriverFact) and pinned.subject == selected
        raw = bytes.fromhex(str(object_from(pinned.native)["content_hex"]))
        dataset_bytes = encode({"sum": "42" if invalid_dataset else sum(json.loads(raw)), "type": "synthetic-dataset"})
        dataset = _publish(custody_root, dataset_bytes)
        _submit(client, dataset_work, "dataset", dataset)
        with pytest.raises(OwnershipConflict):
            client.report(dataset_work)
        if scenario == "changed-custody-scope":
            assert not dataset.sha256.startswith("0")
            with pytest.raises(IntakeRefused, match="outside authorized custody"):
                custody.read(dataset)
            store.close()
            custody = LocalArtifactCustody(custody_root, "fixture-custody", lambda _: True, digest_prefixes=("",))
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                changed, _, _, _ = setup(reopened, "make-dataset", create=False)
                with pytest.raises(IntakeRefused):
                    changed.recover("fixture-go")
                assert review.calls == 0 and not checks_seen
                assert not reopened.load("sensor").satisfactions
            return
        if scenario == "unapproved-checker":
            with pytest.raises(ValueError, match="evidence producer"):
                _settle(client, dataset_work, "unapproved-checker-settled")
            with pytest.raises(ValueError, match="evidence producer"):
                client.report(dataset_work)  # The retained passing receipt is still unapproved.
            assert len(checks_seen) == 1 and review.calls == 0
            assert not store.operations("product-review:") and not store.load("sensor").satisfactions
            return
        if invalid_dataset:
            if scenario == "interrupted-technical-completion":
                with monkeypatch.context() as fault:
                    fault.setattr(store, "_record_work_completion", interrupt_completion)
                    with pytest.raises(RuntimeError, match="synthetic interruption"):
                        _settle(client, dataset_work, "invalid-dataset-settled")
                key = f"rejection:{dataset_work.attempt.attempt_id}"
                assert store.find_operation(key) is None
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    restored = bind(reopened, "make-dataset", create=False)
                    assert restored.report(dataset_work) == "rejected"
                    retained = reopened.artifact(key, "rejected-result")
                    assert restored.report(dataset_work) == "rejected"
                    assert reopened.artifact(key, "rejected-result") == retained
                    release_and_admit(reopened, restored, dataset_work)
                    assert review.calls == 0 and len(checks_seen) == 1
                return
            assert _settle(client, dataset_work, "invalid-dataset-settled") == "rejected"
            attempt_id = dataset_work.attempt.attempt_id
            result = object_from(store.artifact(f"rejection:{attempt_id}", "rejected-result"))
            evidence = result["evidence"]
            assert isinstance(evidence, list)
            assert [(row["check"], row["passed"]) for row in cast(list[dict[str, object]], evidence)] == [
                ("artifact_integrity", True),
                ("schema-v1", False),
            ]
            assert store.find_artifact(f"runtime:{attempt_id}", "pending-owner-candidate") is None
            assert store.find_operation(f"acceptance:{attempt_id}") is None
            assert not store.load("sensor").satisfactions and review.calls == 0
            with pytest.raises(IntakeRefused, match="no ready obligation"):
                client.request("invalid-dataset-report", work_unit="report", lease_seconds=20)
            return
        if scenario == "owner-pending-report-after-expiry":
            evidence_until = now + 1
        if scenario == "expired-during-acceptance-preflight":
            evidence_until = now + 1
        assert _settle(client, dataset_work, "fixture-dataset-settled") == "awaiting_owner_acceptance"
        assert not store.load("sensor").satisfactions
        for blocked in ("dataset", "report"):
            with pytest.raises(IntakeRefused):
                client.request(f"blocked-{blocked}", work_unit=blocked, lease_seconds=20)
        before = store.history("sensor")
        vote = decision(store, client, dataset_work, "dataset-vote", True)

    if scenario == "owner-pending-report-after-expiry":
        now += 101
        assert now < deadline

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        client = bind(store, "make-dataset", create=False)
        if scenario.endswith("expired-during-acceptance-preflight"):
            last_fresh = (
                now + min(knowledge.ttl, source_policy_age - 1) if scenario.startswith("source-") else evidence_until
            )
            admit = store.admit_with_intent
            capture = store._capture_workspace_footprint  # pyright: ignore[reportPrivateUsage] - inject at the store clock cut.

            def advance_during_capture(reference: str):
                nonlocal now
                result = capture(reference)
                now = max(now, last_fresh + 1)
                return result

            def admit_after_expiry(*args: Any, **kwargs: Any):
                with monkeypatch.context() as fault:
                    fault.setattr(store, "_capture_workspace_footprint", advance_during_capture)
                    return admit(*args, **kwargs)

            with monkeypatch.context() as fault:
                fault.setattr(store, "admit_with_intent", admit_after_expiry)
                with pytest.raises(ValueError, match="expired during acceptance preflight"):
                    client.decide_artifact(OWNER, dataset_work, vote)
            assert last_fresh < now < min(dataset_work.claim.expires_at, deadline)
            if scenario.startswith("source-"):
                assert now < evidence_until
            assert store.find_operation(f"acceptance:{dataset_work.attempt.attempt_id}") is None
            assert not store.load("sensor").satisfactions
            assert client.pending_artifact(dataset_work)
            with pytest.raises(IntakeRefused, match="no ready obligation"):
                client.request("stale-evidence-report", work_unit="report", lease_seconds=20)
            return
        if scenario == "owner-pending-report-after-expiry":
            pending = client.pending_artifact(dataset_work)
            authenticated: list[bool] = []
            authenticate = client.worker.authenticate_report
            read = store.find_artifact

            def authenticated_report(*args: Any) -> None:
                authenticate(*args)
                authenticated.append(True)

            def guarded_read(operation: str, name: str) -> bytes | None:
                if operation == dataset_work.claim.operation_id and name == "pending-owner-candidate":
                    assert authenticated, "retained report read preceded caller authentication"
                return read(operation, name)

            with monkeypatch.context() as observe:
                observe.setattr(client.worker, "authenticate_report", authenticated_report)
                observe.setattr(store, "find_artifact", guarded_read)
                assert client.report(dataset_work) == "awaiting_owner_acceptance"
            assert authenticated == [True]
            assert client.report(dataset_work) == "awaiting_owner_acceptance"
            assert client.report(dataset_work) == "awaiting_owner_acceptance"
            assert client.pending_artifact(dataset_work) == pending
            key = f"rejection:{dataset_work.attempt.attempt_id}"
            assert store.find_operation(key) is None
            with pytest.raises(IntakeRefused):
                client.request(
                    "premature-remediation",
                    work_unit="dataset",
                    lease_seconds=20,
                    remediation_of=dataset_work.attempt.attempt_id,
                )
            with pytest.raises(ValueError):
                client.decide_artifact(OWNER, dataset_work, vote)
            assert store.find_operation(f"acceptance:{dataset_work.attempt.attempt_id}") is None
            assert store.history("sensor") == before
            reject = replace(vote, accept=False)
            assert client.decide_artifact(OWNER, dataset_work, reject) == "rejected"
            assert client.report(dataset_work) == "rejected"
            assert store.find_artifact(key, "rejected-result") is not None
            release_and_admit(store, client, dataset_work)
            assert (review.calls, review.lookups, len(checks_seen)) == (1, 0, 1)
            return
        if scenario in {"interrupted-owner-acceptance", "interrupted-owner-rejection"}:
            accepting = scenario == "interrupted-owner-acceptance"
            vote = replace(vote, accept=accepting)
            status = "accepted" if accepting else "rejected"
            key = f"{'acceptance' if accepting else 'rejection'}:{dataset_work.attempt.attempt_id}"
            with monkeypatch.context() as fault:
                if accepting:
                    fault.setattr(store, "record_work_completion", interrupt_completion)
                else:
                    reject = store.commit_artifact_rejection

                    def reject_then_interrupt(*args: Any, **kwargs: Any) -> None:
                        reject(*args, **kwargs)
                        raise RuntimeError("synthetic interruption after atomic rejection commit")

                    fault.setattr(store, "commit_artifact_rejection", reject_then_interrupt)
                with pytest.raises(RuntimeError, match="synthetic interruption"):
                    client.decide_artifact(OWNER, dataset_work, vote)
            retained = store.operation(key)
            store.close()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                restored = bind(reopened, "make-dataset", create=False)
                assert restored.report(dataset_work) == status
                assert restored.decide_artifact(OWNER, dataset_work, vote) == status
                assert reopened.operation(key) == retained
                release_and_admit(reopened, restored, dataset_work)
                assert review.calls == 1 and len(checks_seen) == 1
            return
        if scenario == "changed-root":
            other_root = root / "other-source"
            other_root.mkdir()
            for _, subject in plan.sources:
                (other_root / subject.key).write_bytes((source_root / subject.key).read_bytes())
            other = LocalDocumentKnowledge(selected.binding, other_root, clock, lambda _subject, _now: True)
            changed, workspace, worker, control = setup(store, "other-source-work", source_producer=other)
            with pytest.raises(IntakeRefused):
                changed.recover("fixture-go")
            client.application.knowledge = other
            with pytest.raises(IntakeRefused):
                client.decide_artifact(OWNER, dataset_work, vote)
            client.application.knowledge = knowledge
            assert client.decide_artifact(OWNER, dataset_work, vote) == "accepted"
            client.control.release(dataset_work.claim, evidence="original accepted scope settled")
            renewed = changed.approve(client.approved.proposal, decision_id="other-source-go", expires_at=deadline)
            replacement = changed.client(renewed, WORKER, workspace, worker, control, review)
            replacement.request("other-root-dataset", work_unit="dataset", lease_seconds=20)
            return
        assert store.history("sensor") == before and client.approved.expires_at == deadline
        with pytest.raises(IntakeRefused):
            client.decide_artifact(WORKER, dataset_work, vote)
        with pytest.raises(IntakeRefused):
            client.decide_artifact(OWNER, dataset_work, replace(vote, expected_revision=vote.expected_revision - 1))
        with pytest.raises(IntakeRefused):
            client.decide_artifact(OWNER, dataset_work, replace(vote, pending="0" * 64))
        can_read = False
        with pytest.raises(ValueError):
            client.decide_artifact(OWNER, dataset_work, vote)
        can_read = True
        # Owner admission reads sources once before collection and once at the final guard.
        settings_reads_until_withdrawal = 2
        with pytest.raises(IntakeRefused, match="custody"):
            client.decide_artifact(OWNER, dataset_work, vote)
        assert settings_reads_until_withdrawal == 0 and not custody_available
        assert store.find_operation(f"acceptance:{dataset_work.attempt.attempt_id}") is None
        assert not store.load("sensor").satisfactions
        with pytest.raises(IntakeRefused, match="no ready obligation"):
            client.request("custody-withdrawn-report", work_unit="report", lease_seconds=20)
        settings_reads_until_withdrawal = None
        custody_available = True
        assert client.decide_artifact(OWNER, dataset_work, vote) == "accepted"
        assert client.decide_artifact(OWNER, dataset_work, vote) == "accepted"
        assert review.calls == (0 if unreviewed_loss else 1) and len(checks_seen) == 1
        with pytest.raises(IntakeRefused):
            client.decide_artifact(OWNER, dataset_work, replace(vote, accept=False))
        client.control.release(dataset_work.claim, evidence="accepted dataset workspace settled")
        if scenario == "order-only-predecessor":
            withdrawn_locators.add(dataset.locator)
            successor = bind(store, "order-only")
            with pytest.raises(IntakeRefused, match="outside authorized custody"):
                successor.request("order-only", work_unit="report", lease_seconds=20)
            assert successor.request("independent", lease_seconds=20).attempt.work_unit_id == "unrelated"
            assert len(store.load("sensor").satisfactions) == 1
            return

        if unreviewed_loss:
            note = bind(store, "lost-note")
            work = note.request("lost-note", work_unit="unrelated", lease_seconds=100)
            note.start(work)
            output = _publish(custody_root, b"Independent note")
            wrong_output = scenario == "unreviewed-wrong-output"
            _submit(note, work, "wrong" if wrong_output else "note", output)
            path = custody_root / output.locator
            note_workspace = cast(OrdinaryArtifactWorkspace, note.workspace)
            recheck = note_workspace.recheck_collection
            if scenario in {"unreviewed-root-outage", "unreviewed-directory-outage", "unreviewed-directory-replaced"}:
                collect = note_workspace.collect

                def interrupt_collection(attempt: AttemptSpec, claim: Any) -> Any:
                    collect(attempt, claim)
                    raise RuntimeError("synthetic collection interruption")

                with monkeypatch.context() as fault:
                    fault.setattr(note_workspace, "collect", interrupt_collection)
                    with pytest.raises(RuntimeError, match="collection interruption"):
                        _settle(note, work, "note-submission-settled")
                directory = custody_root if scenario == "unreviewed-root-outage" else custody_root / "sha256"
                displaced = directory.with_name(directory.name + "-unavailable")
                directory.rename(displaced)
                if scenario == "unreviewed-directory-replaced":
                    directory.mkdir()
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    restored = bind(reopened, "lost-note", create=False)
                    try:
                        with pytest.raises(IntakeRefused, match="custody unavailable"):
                            restored.report(work)
                        assert reopened.find_operation(f"rejection:{work.attempt.attempt_id}") is None
                    finally:
                        if scenario == "unreviewed-directory-replaced":
                            directory.rmdir()
                        displaced.rename(directory)
                    assert restored.report(work) == "accepted"
                return
            if scenario == "unreviewed-missing-check-result":
                finalize = store.finalize_artifact
                before_count = len(checks_seen)

                def interrupt_result(operation: str, name: str, data: bytes) -> str:
                    if operation.startswith("verification:") and name == "result" and len(checks_seen) > before_count:
                        raise RuntimeError("synthetic lost check result")
                    return finalize(operation, name, data)

                with monkeypatch.context() as fault:
                    fault.setattr(store, "finalize_artifact", interrupt_result)
                    with pytest.raises(RuntimeError, match="lost check result"):
                        _settle(note, work, "note-submission-settled")
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    restored = bind(reopened, "lost-note", create=False)
                    (operation,) = [
                        op
                        for op in reopened.operations(f"verification:{work.attempt.attempt_id}:")
                        if op.status == "dispatched"
                    ]
                    assert restored.report(work) == "verification_unknown"
                    now += 101
                    assert restored.report(work) == "verification_unknown"
                    assert reopened.find_operation(f"rejection:{work.attempt.attempt_id}") is None
                    with pytest.raises(OwnershipConflict, match="unreconciled effect"):
                        restored.control.release(work.claim, evidence="no exact witness")
                    other = bind(reopened, "other")
                    with pytest.raises(ValueError, match="capacity"):
                        other.request("no-active-slot", work_unit="report", lease_seconds=20)
                    with pytest.raises(OwnershipConflict, match="delivery fence"):
                        reopened.record_work_settlement(
                            operation.operation_id, "wrong fence", expected_fence=operation.fence + 1
                        )
                    reopened.record_work_settlement(
                        operation.operation_id, "synthetic exact trusted settlement", expected_fence=operation.fence
                    )
                    assert restored.report(work) == "rejected"
                    restored.control.release(work.claim, evidence="exact trusted settlement")
                    assert (
                        other.request("available-slot", work_unit="report", lease_seconds=20).attempt.work_unit_id
                        == "report"
                    )
                    assert reopened.operation(operation.operation_id) == operation
                    assert len(checks_seen) == before_count + 1
                return
            if scenario in {"unreviewed-before-check-dispatch", "unreviewed-expired-before-check-dispatch"}:
                dispatch = store.claim_owned_operation

                def interrupt_dispatch(claim: Any, operation: str, subject: str, lease_seconds: int) -> int:
                    if operation.startswith("verification:"):
                        assert store.operation(operation).attempts == 0
                        raise RuntimeError("synthetic pre-dispatch interruption")
                    return dispatch(claim, operation, subject, lease_seconds)

                before_checks = tuple(checks_seen)
                with monkeypatch.context() as fault:
                    fault.setattr(store, "claim_owned_operation", interrupt_dispatch)
                    with pytest.raises(RuntimeError, match="pre-dispatch interruption"):
                        _settle(note, work, "lost-note-settled")
                ended = scenario == "unreviewed-expired-before-check-dispatch"
                now = deadline + 1 if ended else now + 101
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    restored = bind(reopened, "lost-note", create=False)
                    assert restored.report(work) == ("authority_ended" if ended else "rejected")
                    checks = reopened.operations(f"verification:{work.attempt.attempt_id}:")
                    assert len(checks) == 1 and checks[0].attempts == 0
                    restored.control.release(work.claim, evidence="undispatched check retired")
                    if ended:
                        assert reopened.find_operation(f"rejection:{work.attempt.attempt_id}") is None
                        assert tuple(checks_seen) == before_checks
                        return
                    repair = bind(reopened, "replace-note")
                    assert (
                        repair.request(
                            "replace-note",
                            work_unit="unrelated",
                            lease_seconds=20,
                            remediation_of=work.attempt.attempt_id,
                        ).attempt.remediation_of
                        == work.attempt.attempt_id
                    )
                assert tuple(checks_seen) == before_checks and review.calls == 0
                return
            if scenario == "unreviewed-check-settlement-loss":
                settle = store.record_work_settlement

                def interrupt_check(operation_id: str, evidence: str, *, expected_fence: int) -> None:
                    if operation_id.startswith("verification:"):
                        assert store.find_artifact(operation_id, "result") is not None
                        raise RuntimeError("synthetic check settlement interruption")
                    settle(operation_id, evidence, expected_fence=expected_fence)

                with monkeypatch.context() as fault:
                    fault.setattr(store, "record_work_settlement", interrupt_check)
                    with pytest.raises(RuntimeError, match="check settlement interruption"):
                        _settle(note, work, "lost-note-settled")
                path.unlink()
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    restored = bind(reopened, "lost-note", create=False)
                    assert restored.report(work) == "rejected"
                    restored.control.release(work.claim, evidence="retained check settled")
                    checks = reopened.operations(f"verification:{work.attempt.attempt_id}:")
                    assert len(checks) == 1 and checks[0].attempts == 1 and checks[0].status == "accepted"
                    repair = bind(reopened, "replace-note")
                    replacement = repair.request(
                        "replace-note", work_unit="unrelated", lease_seconds=20, remediation_of=work.attempt.attempt_id
                    )
                    repair.start(replacement)
                    assert b"exact artifact custody invalidated" in repair.context(replacement)
                    assert not reopened.operations("product-review:")
                return
            if wrong_output:
                with pytest.raises(IntakeRefused, match="exact declared named outputs"):
                    _settle(note, work, "lost-note-settled")
                assert store.find_artifact(work.claim.operation_id, "ownership-candidate") is None
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    repaired = bind(reopened, "lost-note", create=False)
                    _submit(repaired, work, "note", output)
                    repaired.control.reconcile(
                        work.claim, repaired.control.observe(work.claim), evidence="corrected exact descriptor"
                    )
                    assert repaired.report(work) == "accepted"
                return
            if scenario == "unreviewed-verification-loss":
                read = custody.read

                def lose_during_check(item: ExternalArtifact, *, retain: bool = False):
                    if (
                        item == output
                        and store.find_artifact(work.claim.operation_id, "external-custody-manifest") is not None
                        and path.exists()
                    ):
                        path.unlink()
                    return read(item, retain=retain)

                with monkeypatch.context() as fault:
                    fault.setattr(custody, "read", lose_during_check)
                    assert _settle(note, work, "lost-note-settled") == "rejected"
                store.close()
                with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                    restored = bind(reopened, "lost-note", create=False)
                    assert restored.report(work) == "rejected"
                    restored.control.release(work.claim, evidence="local check failure settled")
                    assert not reopened.operations("product-review:")
                    repair = bind(reopened, "replace-note")
                    replacement = repair.request(
                        "replace-note", work_unit="unrelated", lease_seconds=20, remediation_of=work.attempt.attempt_id
                    )
                    repair.start(replacement)
                    assert b"missing, stale, mismatched or failing" in repair.context(replacement)
                return

            def lose_output(attempt: AttemptSpec, collection: ExternalCollection) -> None:
                path.unlink()
                recheck(attempt, collection)

            with monkeypatch.context() as fault:
                if scenario == "unreviewed-first-collection-loss":
                    path.unlink()
                else:
                    fault.setattr(note.workspace, "recheck_collection", lose_output)
                with pytest.raises(IntakeRefused, match="custody unavailable"):
                    _settle(note, work, "lost-note-settled")
            if scenario == "unreviewed-first-collection-loss":
                assert store.find_artifact(work.claim.operation_id, "ownership-candidate") is not None
                assert store.find_artifact(work.claim.operation_id, "external-custody-manifest") is None
                assert store.load("sensor").attempt(work.attempt.attempt_id).status.value == "executing"
                now += 101
                assert now < deadline
            store.close()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                restored = bind(reopened, "lost-note", create=False)
                withdrawn_locators.add(output.locator)
                with pytest.raises(IntakeRefused, match="outside authorized custody"):
                    restored.report(work)
                assert reopened.find_operation(f"rejection:{work.attempt.attempt_id}") is None
                withdrawn_locators.clear()
                assert restored.report(work) == "rejected"
                assert not reopened.operations("product-review:") and review.calls == 0
                assert reopened.find_operation(f"acceptance:{work.attempt.attempt_id}") is None
                restored.control.release(work.claim, evidence="exact custody invalidation settled")
                repair = bind(reopened, "replace-note")
                with pytest.raises(IntakeRefused, match="lineage"):
                    repair.request("unlinked-note", work_unit="unrelated", lease_seconds=20)
                replacement = repair.request(
                    "replace-note", work_unit="unrelated", lease_seconds=20, remediation_of=work.attempt.attempt_id
                )
                repair.start(replacement)
                assert b"exact artifact custody invalidated" in repair.context(replacement)
            return

        if scenario == "changed-producers":
            review.reject_first_report = False
            pending = bind(store, "pending-report")
            pending_work = pending.request("pending-report", work_unit="report", lease_seconds=100)
            pending.start(pending_work)
            _submit(pending, pending_work, "report", _publish(custody_root, b"# Synthetic report\n\nSum: 42\n"))
            assert _settle(pending, pending_work, "pending-report-settled") == "awaiting_owner_acceptance"
            pending_vote = decision(store, pending, pending_work, "old-policy-vote", True)
            original = store.load("sensor")
            accepted_id = f"acceptance:{dataset_work.attempt.attempt_id}"
            accepted = store.operation(accepted_id)
            revised, workspace, worker, control = setup(
                store,
                "removed-producer",
                owner_policy=replace(policy, evidence_producers=policy.evidence_producers - {"fixture-checker"}),
            )
            with pytest.raises(IntakeRefused):
                revised.recover("fixture-go")
            approval = revised.approve(client.approved.proposal, decision_id="new-producers", expires_at=deadline)
            assert approval.program.spec.digest != original.spec.digest
            with pytest.raises(IntakeRefused, match="approval or current Program differs"):
                client.request("stale-policy", work_unit="report", lease_seconds=20)
            with pytest.raises(IntakeRefused, match="approval or current Program differs"):
                pending.decide_artifact(
                    OWNER, pending_work, replace(pending_vote, expected_revision=approval.program.revision)
                )
            assert store.find_operation(f"acceptance:{pending_work.attempt.attempt_id}") is None
            current = revised.client(approval, WORKER, workspace, worker, control, review)
            with pytest.raises(IntakeRefused, match="no ready obligation"):
                current.request("stale-predecessor", work_unit="report", lease_seconds=20)
            assert store.load("sensor").satisfactions == original.satisfactions
            assert store.operation(accepted_id) == accepted
            return

        report = bind(store, "report-first")
        if scenario in {"source-expired-during-preparation-preflight", "source-expired-during-start-preflight"}:
            during_start = scenario == "source-expired-during-start-preflight"
            capture = store._capture_workspace_footprint  # pyright: ignore[reportPrivateUsage] - inject at the store clock cut.
            method = "admit" if during_start else "accept_ordinary_preparation"
            operation = getattr(store, method)
            original_revision = store.load("sensor").revision
            handoff = report.request("report", work_unit="report", lease_seconds=100) if during_start else None
            last_fresh = now + knowledge.ttl

            def advance_during_capture(reference: str):
                nonlocal now
                result = capture(reference)
                now = last_fresh + 1
                return result

            def handoff_after_expiry(*args: Any, **kwargs: Any):
                with monkeypatch.context() as fault:
                    fault.setattr(store, "_capture_workspace_footprint", advance_during_capture)
                    return operation(*args, **kwargs)

            with monkeypatch.context() as fault:
                fault.setattr(store, method, handoff_after_expiry)
                with pytest.raises(ValueError, match="expired during .* preflight"):
                    if handoff is not None:
                        report.start(handoff)
                    else:
                        report.request("report", work_unit="report", lease_seconds=100)
            retained = store.load("sensor").attempts[-1]
            assert retained.spec.work_unit_id == "report" and retained.status.value == "prepared"
            if not during_start:
                claim = report.worker.claim("report", original_revision, retained.spec, lease_seconds=100)
                assert not store.find_ordinary_preparation(claim)
            return
        if scenario in {
            "lost-approval-and-custody",
            "approved-integrity-mismatch",
            "cold-custody-review-recovery",
            "cold-knowledge-review-recovery",
        }:
            review.reject_first_report = False
        before_request = store.history("sensor")
        before_revision = store.load("sensor").revision
        settings_reads_until_withdrawal = 1
        with pytest.raises(IntakeRefused, match="custody"):
            report.request("report", work_unit="report", lease_seconds=100)
        assert settings_reads_until_withdrawal == 0 and store.history("sensor") == before_request
        settings_reads_until_withdrawal = 2
        custody_available = True
        with pytest.raises(IntakeRefused, match="custody"):
            report.request("report", work_unit="report", lease_seconds=100)
        assert settings_reads_until_withdrawal == 0
        # A durable claim alone cannot start work without admitted preparation.
        interrupted = store.load("sensor").attempts[-1].spec
        claim = report.worker.claim("report", before_revision, interrupted, lease_seconds=100)
        unprepared = OrdinaryHandoff(interrupted, claim)
        assert not store.find_ordinary_preparation(claim)
        with pytest.raises(IntakeRefused, match="exact artifact Program Attempt"):
            report.start(unprepared)
        settings_reads_until_withdrawal = None
        custody_available = True
        report_work = report.request("report", work_unit="report", lease_seconds=100)
        settings_reads_until_withdrawal = 1
        with pytest.raises(IntakeRefused, match="custody"):
            report.start(report_work)
        assert store.load("sensor").attempt(report_work.attempt.attempt_id).status.value == "prepared"
        settings_reads_until_withdrawal = None
        custody_available = True
        report.start(report_work)
        settings_reads_until_withdrawal = 1
        with pytest.raises(IntakeRefused, match="custody"):
            report.read_artifact_input(report_work, "dataset")
        settings_reads_until_withdrawal = None
        custody_available = True
        assert report.read_artifact_input(report_work, "dataset") == dataset_bytes
        failed_output = _publish(custody_root, b"# Synthetic report\n\nSum: 41\n")
        technical = scenario == "interrupted-technical-rejection"
        if technical:
            failed_output = _publish(custody_root, b"invalid report")
        _submit(report, report_work, "report", failed_output)
        if scenario in {"before-review-dispatch", "stopped-before-review-dispatch"}:
            dispatch = store.claim_owned_operation

            def interrupt_review(claim: Any, operation: str, subject: str, lease_seconds: int) -> int:
                if operation.startswith("product-review:"):
                    assert store.operation(operation).attempts == 0
                    raise RuntimeError("synthetic pre-review interruption")
                return dispatch(claim, operation, subject, lease_seconds)

            with monkeypatch.context() as fault:
                fault.setattr(store, "claim_owned_operation", interrupt_review)
                with pytest.raises(RuntimeError, match="pre-review interruption"):
                    _settle(report, report_work, "before-review-settled")
            stopped = scenario == "stopped-before-review-dispatch"
            if stopped:
                report.application.stop(report.approved, "Synthetic stop before review dispatch")
            store.close()
            now += 101
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                restored = bind(reopened, "report-first", create=False)
                assert restored.report(report_work) == ("authority_ended" if stopped else "rejected")
                if stopped:
                    assert reopened.find_operation(f"rejection:{report_work.attempt.attempt_id}") is None
                    restored.control.release(report_work.claim, evidence="stopped before review delivery")
                    assert (review.calls, review.lookups) == (1, 0)
                    return
                release_and_admit(reopened, restored, report_work)
                assert all(op.attempts == 0 for op in reopened.operations("product-review:") if op.status == "intent")
            assert (review.calls, review.lookups) == (1, 0)
            return
        if scenario in {
            "lost-owner-escalation-reply",
            "lost-rejection-after-claim-expiry",
            "lost-rejection-after-program-expiry",
        }:
            escalation = scenario == "lost-owner-escalation-reply"
            review.reject_first_report = not escalation
            review.escalate = escalation
            review.unknown = True
            assert _settle(report, report_work, "lost-escalation-settled") == "review_unknown"
            with pytest.raises(OwnershipConflict):
                report.control.release(report_work.claim, evidence="unresolved review must hold original claim")
            assert store.find_operation(f"rejection:{report_work.attempt.attempt_id}") is None
            store.close()
            (custody_root / failed_output.locator).unlink()
            review.unknown = False
            now += 61 if escalation else 101
            expired = scenario == "lost-rejection-after-program-expiry"
            if expired:
                now = deadline + 1
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                restored = bind(reopened, "report-first", create=False)
                if expired:
                    assert restored.report(report_work) == "review_settled"
                    assert reopened.find_operation(f"acceptance:{report_work.attempt.attempt_id}") is None
                    restored.control.release(report_work.claim, evidence="receipt recovered without current authority")
                    with pytest.raises(ValueError):
                        restored.request("expired", work_unit="unrelated", lease_seconds=20)
                    assert (review.calls, review.lookups) == (2, 1)
                    return
                status = "owner_decision_needed" if escalation else "rejected"
                assert restored.report(report_work) == status
                assert restored.report(report_work) == status
                if not escalation:
                    restored.control.release(report_work.claim, evidence="expired claim exact rejection settled")
                    replacement = bind(reopened, "after-expiry")
                    assert (
                        replacement.request(
                            "after-expiry",
                            work_unit="report",
                            lease_seconds=20,
                            remediation_of=report_work.attempt.attempt_id,
                        ).attempt.remediation_of
                        == report_work.attempt.attempt_id
                    )
                    assert (review.calls, review.lookups) == (2, 1)
                    return
                assert reopened.find_operation(f"acceptance:{report_work.attempt.attempt_id}") is None
                with pytest.raises(IntakeRefused, match="does not authorize automatic remediation"):
                    restored.request(
                        "refused", work_unit="report", lease_seconds=20, remediation_of=report_work.attempt.attempt_id
                    )
                release_and_admit(reopened, restored, report_work)
            assert (review.calls, review.lookups) == (2, 1)
            return
        if scenario == "expired-during-review":
            review.reject_first_report = False
            evidence_until = now + 1

            def advance_clock() -> None:
                nonlocal now
                now += 2

            review.before_reply = advance_clock
            assert _settle(report, report_work, "expired-evidence-settled") == "rejected"
            store.close()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                restored = bind(reopened, "report-first", create=False)
                assert restored.report(report_work) == "rejected"
                restored.control.release(report_work.claim, evidence="settled technical rejection")
                repair = bind(reopened, "fresh-report")
                retry = repair.request(
                    "fresh-report", work_unit="report", lease_seconds=20, remediation_of=report_work.attempt.attempt_id
                )
                repair.start(retry)
                assert b"verification failed despite independent review approval" in repair.context(retry)
                assert len(reopened.load("sensor").satisfactions) == 1
            assert review.calls == 2
            return
        escalation = scenario == "interrupted-owner-escalation"
        if escalation:
            review.reject_first_report = False
            review.escalate = True
        if scenario == "interrupted-rejection" or technical or escalation:
            commit = store.commit_artifact_rejection
            interrupted: list[tuple[str, dict[str, object]]] = []

            def interrupt(claim: Any, revision: int, effect: str, request: dict[str, object], data: bytes) -> None:
                interrupted.append((effect, request))
                with monkeypatch.context() as fault:
                    fault.setattr(store, "_record_work_completion", interrupt_completion)
                    commit(claim, revision, effect, request, data)

            with monkeypatch.context() as fault:
                fault.setattr(store, "commit_artifact_rejection", interrupt)
                with pytest.raises(RuntimeError, match="synthetic interruption"):
                    _settle(report, report_work, "report-first-settled")
            rejection_id = f"rejection:{report_work.attempt.attempt_id}"
            assert store.find_operation(rejection_id) is None
            assert store.find_artifact(rejection_id, "rejected-result") is None
            # Simulate a legacy schema-8 cut that persisted only the intent.
            effect, request = interrupted[0]
            store.intent(rejection_id, effect, request)
            original_intent = store.operation(rejection_id)
            manifest = object_from(encode(object_from(original_intent.request_json.encode())["request"]))["manifest"]
            assert isinstance(manifest, str)
            original_result = store.artifact(report_work.claim.operation_id, "verification:" + manifest[7:])
            original_checks = tuple(checks_seen)
            store.close()
            (custody_root / failed_output.locator).unlink()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                recovered = bind(reopened, "report-first", create=False)
                assert recovered.report(report_work) == ("owner_decision_needed" if escalation else "rejected")
                assert reopened.operation(rejection_id) == original_intent
                assert reopened.artifact(rejection_id, "rejected-result") == original_result
                recovered.control.release(report_work.claim, evidence="recovered rejection settled")
                retry = bind(reopened, "after-interruption")
                if escalation:
                    with pytest.raises(IntakeRefused, match="does not authorize automatic remediation"):
                        retry.request(
                            "after-interruption",
                            work_unit="report",
                            lease_seconds=20,
                            remediation_of=report_work.attempt.attempt_id,
                        )
                    assert (review.calls, review.lookups) == (2, 0)
                    return
                work = retry.request(
                    "after-interruption",
                    work_unit="report",
                    lease_seconds=20,
                    remediation_of=report_work.attempt.attempt_id,
                )
                assert work.attempt.remediation_of == report_work.attempt.attempt_id
            assert (review.calls, review.lookups) == (1 if technical else 2, 0)
            assert tuple(checks_seen) == original_checks
            return
        if scenario == "amended-undispatched-review":
            dispatch = store.claim_owned_operation

            def interrupt_undispatched(claim: Any, operation: str, subject: str, lease: int) -> int:
                if operation.startswith("product-review:"):
                    raise RuntimeError("synthetic pre-dispatch interruption")
                return dispatch(claim, operation, subject, lease)

            with monkeypatch.context() as fault:
                fault.setattr(store, "claim_owned_operation", interrupt_undispatched)
                with pytest.raises(RuntimeError, match="pre-dispatch interruption"):
                    _settle(report, report_work, "report-first-settled")
            proposal = report.application.propose_artifacts("sensor", "Amended sensor objective", plan)
            report.application.approve(proposal, decision_id="review-amendment", expires_at=deadline)
            store.close()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                app, workspace, worker, control = setup(reopened, "report-first", create=False)
                original = app.client(
                    app.recover("fixture-go", reconcile_only=True), WORKER, workspace, worker, control, review
                )
                assert original.report(report_work) == "superseded"
                assert reopened.find_operation(f"rejection:{report_work.attempt.attempt_id}") is None
                control.release(report_work.claim, evidence="exact review never dispatched")
                unrelated = bind(reopened, "after-amendment-review", approval="review-amendment")
                assert unrelated.request("after-amendment-review", work_unit="unrelated", lease_seconds=20)
                assert review.calls == 1
            return
        review.unknown = True
        assert _settle(report, report_work, "report-first-settled") == "review_unknown"
        assert report.report(report_work) == "review_unknown" and review.calls == 2
        review_id = review.result.review_id if review.result is not None else "missing"
        original_review = store.operation(review_id)
        review_intent = object_from(encode(object_from(original_review.request_json.encode())["request"]))
        assert review_intent["producer_binding"] == {
            "reviewer_id": "cold-reviewer",
            "scope": "fixture-project",
            "version": "1",
        }
        if scenario == "amended-review-recovery":
            proposal = report.application.propose_artifacts("sensor", "Amended sensor objective", plan)
            report.application.approve(proposal, decision_id="review-amendment", expires_at=deadline)

    if scenario in {"cold-custody-review-recovery", "cold-knowledge-review-recovery"}:
        identity = custody.root_identity
        namespace = custody.namespace_identity
        custody_missing = scenario == "cold-custody-review-recovery"
        unavailable = custody_root if custody_missing else source_root
        unavailable.rename(unavailable.with_name("root-unavailable"))
        with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
            cold = LocalArtifactCustody(
                custody_root,
                custody.key,
                lambda _: True,
                digest_prefixes=("",),
                root_identity=identity,
                namespace_identity=namespace,
            )
            cold_source = (
                None
                if custody_missing
                else LocalDocumentKnowledge(
                    selected.binding,
                    source_root,
                    clock,
                    lambda _subject, _now: True,
                    root_identity=knowledge.root_identity,
                )
            )
            app, workspace, worker, control = setup(
                reopened, "report-first", create=False, custody_override=cold, source_producer=cold_source
            )
            original = app.client(
                app.recover("fixture-go", reconcile_only=True), WORKER, workspace, worker, control, review
            )
            review.unknown = False
            now += 61
            assert original.report(report_work) == "review_settled"
            assert reopened.find_operation(f"acceptance:{report_work.attempt.attempt_id}") is None
            assert reopened.find_operation(f"rejection:{report_work.attempt.attempt_id}") is None
            assert reopened.operation(review_id).attempts == 1 and review.calls == 2
            control.release(report_work.claim, evidence="original review receipt after cold restart")
            if custody_missing:
                with pytest.raises(IntakeRefused, match="custody unavailable"):
                    cold.read(failed_output)
            else:
                with pytest.raises(IntakeRefused, match="receipt reconciliation only"):
                    original.request("no-fresh-work", lease_seconds=20)
        return
    if scenario == "amended-review-recovery":
        with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
            app, workspace, worker, control = setup(reopened, "report-first", create=False)
            with pytest.raises(IntakeRefused, match="historical approval"):
                app.recover("fixture-go")
            current = app.client(app.recover("review-amendment"), WORKER, workspace, worker, control, review)
            with pytest.raises(IntakeRefused, match="exact artifact Program Attempt"):
                current.report(report_work)
            original = app.client(
                app.recover("fixture-go", reconcile_only=True), WORKER, workspace, worker, control, review
            )
            with pytest.raises(IntakeRefused, match="current Program differs"):
                original.request("superseded", work_unit="unrelated", lease_seconds=20)
            with pytest.raises(OwnershipConflict):
                control.release(report_work.claim, evidence="cannot release unknown review")
            review.unknown = False
            now += 61
            previous = reopened.load("sensor")
            assert original.report(report_work) == "review_settled"
            assert reopened.load("sensor") == previous
            assert reopened.find_operation(f"acceptance:{report_work.attempt.attempt_id}") is None
            assert reopened.find_operation(f"rejection:{report_work.attempt.attempt_id}") is None
            assert reopened.operation(review_id).attempts == 1 and review.calls == 2
            control.release(report_work.claim, evidence="original review settled without dispatch")
            unrelated = bind(reopened, "after-amendment-review", approval="review-amendment")
            assert unrelated.request("after-amendment-review", work_unit="unrelated", lease_seconds=20)
        return

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        report = bind(store, "report-first", create=False)
        review.unknown = False
        now += 61  # The original dispatch lease elapsed, not a new delivery authorization.
        replacement = Review(deadline, clock, replace(REVIEW_BINDING, version="2"))
        app, workspace, worker, control = setup(store, "report-first", create=False)
        with pytest.raises(IntakeRefused):
            app.client(report.approved, WORKER, workspace, worker, control, replacement)
        report.reviewer = replacement
        with pytest.raises(ValueError, match="approved producer binding"):
            report.report(report_work)
        assert replacement.calls == replacement.lookups == 0 and store.operation(review_id) == original_review
        report.reviewer = review
        if scenario == "absent-review":
            review.unknown = True
            assert report.report(report_work) == "review_unknown"
            with pytest.raises(OwnershipConflict):
                report.control.release(report_work.claim, evidence="review still unknown")
            with pytest.raises(IntakeRefused, match="no ready obligation"):
                report.request(
                    "unknown-remediation",
                    work_unit="report",
                    lease_seconds=20,
                    remediation_of=report_work.attempt.attempt_id,
                )
            review.unknown = False
            review.result = None
            checks_before = tuple(checks_seen)
            assert report.report(report_work) == "review_absent"
            op = store.operation(review_id)
            assert (op.attempts, op.fence, op.status) == (1, original_review.fence, "rejected")
            store.close()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                report = bind(reopened, "report-first", create=False)
                assert report.report(report_work) == "review_absent"
                report.control.release(report_work.claim, evidence="authoritative absence; original task settled")
                repair = bind(reopened, "report-after-absence")
                replacement_work = repair.request(
                    "after-absence", work_unit="report", lease_seconds=20, remediation_of=report_work.attempt.attempt_id
                )
                assert replacement_work.attempt.remediation_of == report_work.attempt.attempt_id
                assert reopened.find_artifact(review_id, "review-receipt") is None
                repair.start(replacement_work)
                assert b"original review delivery authoritatively absent" in repair.context(replacement_work)
                assert reopened.find_operation(f"acceptance:{report_work.attempt.attempt_id}") is None
                assert len(reopened.load("sensor").satisfactions) == 1
            assert (review.calls, review.lookups) == (2, 2)
            assert tuple(checks_seen) == checks_before
            return
        if scenario in {"lost-review-and-custody", "lost-approval-and-custody", "approved-integrity-mismatch"}:
            path = custody_root / failed_output.locator
            if scenario == "approved-integrity-mismatch":
                review.unknown = True
                path.chmod(0o644)
                path.write_bytes(b"X" * failed_output.size)
                path.chmod(0o444)
                assert report.report(report_work) == "review_unknown"
                assert store.find_operation(f"rejection:{report_work.attempt.attempt_id}") is None
                review.unknown = False
            else:
                path.unlink()
            checks_before = tuple(checks_seen)
            assert report.report(report_work) == "rejected"
            assert store.operation(review_id).status == "accepted"
            assert store.find_artifact(review_id, "review-receipt") is not None
            assert store.operation(review_id).attempts == 1 and review.calls == 2
            assert store.find_operation(f"acceptance:{report_work.attempt.attempt_id}") is None
            assert len(store.load("sensor").satisfactions) == 1
            report.control.release(report_work.claim, evidence="recovered original review; candidate unavailable")
            store.close()
            with SQLiteProgramStore(db, boot_clock=boot_clock) as reopened:
                historical_report = bind(reopened, "report-first", create=False)
                rejection_id = f"rejection:{report_work.attempt.attempt_id}"
                recorded = (reopened.operation(rejection_id), reopened.operation(review_id))
                assert historical_report.report(report_work) == "rejected"
                assert (reopened.operation(rejection_id), reopened.operation(review_id)) == recorded
                if scenario == "lost-approval-and-custody":
                    independent = bind(reopened, "independent-after-rejection")
                    chosen = independent.request("independent-after-rejection", lease_seconds=20)
                    assert chosen.attempt.work_unit_id == "unrelated"
                repair = bind(reopened, "report-after-loss")
                retry = repair.request(
                    "after-loss", work_unit="report", lease_seconds=20, remediation_of=report_work.attempt.attempt_id
                )
                repair.start(retry)
                assert repair.read_artifact_input(retry, "dataset") == dataset_bytes
                assert review.result is not None
                if scenario == "lost-review-and-custody":
                    assert review.result.findings[0].reason.encode() in repair.context(retry)
                else:
                    assert review.result.verdict is ProductReviewVerdict.APPROVE
                    assert b"exact reviewed artifact custody lost" in repair.context(retry)
                assert len(reopened.load("sensor").satisfactions) == 1
            assert (review.calls, review.lookups) == (2, 2 if scenario == "approved-integrity-mismatch" else 1)
            assert tuple(checks_seen) == checks_before
            return
        assert report.report(report_work) == "rejected" and review.calls == 2 and review.lookups == 1
        assert store.operation(review_id).attempts == 1
        report.control.release(report_work.claim, evidence="settled descriptor workspace retained")
        repair = bind(store, "report-repair")
        repaired = repair.request(
            "report-repair", work_unit="report", lease_seconds=100, remediation_of=report_work.attempt.attempt_id
        )
        repair.start(repaired)
        assert b"Use the approved report format" in repair.context(repaired)
        report_bytes = b"# Synthetic report\n\nSum: 42\n"
        _submit(repair, repaired, "report", _publish(custody_root, b"# Synthetic report\n\nSum: 40\n"))
        evidence_until = now + 1
        assert _settle(repair, repaired, "report-repair-settled") == "awaiting_owner_acceptance"
        with pytest.raises(OperationConflict):
            repair.decide_artifact(OWNER, repaired, decision(store, repair, repaired, vote.key, False))
        reject = decision(store, repair, repaired, "report-reject", False)
        retained_pending = repair.pending_artifact(repaired)
        pending_reference = str(object_from(retained_pending)["verification"])
        verification_name = "verification:" + pending_reference.removeprefix("sha256:")
        retained_verification = store.artifact(f"runtime:{repaired.attempt.attempt_id}", verification_name)

    now += 2
    evidence_until = deadline
    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        repair = bind(store, "report-repair", create=False)
        assert repair.pending_artifact(repaired) == retained_pending
        with pytest.raises(ValueError, match="pending candidate no longer has current exact-subject verification"):
            repair.decide_artifact(OWNER, repaired, replace(reject, key="stale-accept", accept=True))
        assert store.find_operation(f"acceptance:{repaired.attempt.attempt_id}") is None
        with pytest.raises(IntakeRefused, match="no ready obligation"):
            repair.request("expired-pending-image", work_unit="image", lease_seconds=20)
        calls = (review.calls, review.lookups, len(checks_seen))
        now = repaired.claim.expires_at
        assert now < deadline
        with pytest.raises(IntakeRefused, match="authenticated owner"):
            repair.decide_artifact(WORKER, repaired, reject)
        with pytest.raises(ValueError, match="current Program revision"):
            repair.decide_artifact(OWNER, repaired, replace(reject, expected_revision=reject.expected_revision - 1))
        assert repair.decide_artifact(OWNER, repaired, reject) == "rejected"
        assert repair.decide_artifact(OWNER, repaired, reject) == "rejected"
        rejected = object_from(store.artifact(f"rejection:{repaired.attempt.attempt_id}", "rejected-result"))
        assert rejected["evidence"] == object_from(retained_verification)["evidence"]
        assert store.artifact(f"runtime:{repaired.attempt.attempt_id}", verification_name) == retained_verification
        assert (review.calls, review.lookups, len(checks_seen)) == calls
        assert repair.report(repaired) == "rejected"
        assert len(store.load("sensor").satisfactions) == 1
        store.record_usage(
            dataset_work.claim.operation_id,
            UsageObservation(
                "synthetic-usage",
                dataset_work.attempt.attempt_id,
                "synthetic-receipt",
                "elapsed",
                "seconds",
                Decimal(2),
                Provenance.PROVIDER_REPORT,
                "fixture-worker",
                now,
            ),
        )
        repair.control.release(repaired.claim, evidence="owner-rejected settled descriptor retained")
        final_report = bind(store, "report-final")
        final_work = final_report.request(
            "report-final", work_unit="report", lease_seconds=100, remediation_of=repaired.attempt.attempt_id
        )
        final_report.start(final_work)
        assert reject.reason.encode() in final_report.context(final_work)
        report_artifact = _publish(custody_root, report_bytes)
        _submit(final_report, final_work, "report", report_artifact)
        assert _settle(final_report, final_work, "report-final-settled") == "awaiting_owner_acceptance"
        assert (
            final_report.decide_artifact(
                OWNER, final_work, decision(store, final_report, final_work, "report-vote", True)
            )
            == "accepted"
        )
        assert len(store.load("sensor").satisfactions) == 2
        final_report.control.release(final_work.claim, evidence="accepted report workspace settled")
        source.write_bytes(b"[0]")
        unrelated = bind(store, "note")
        withdrawn_locators.add(report_artifact.locator)
        note = unrelated.request("note", lease_seconds=100)
        assert note.attempt.work_unit_id == "unrelated"
        withdrawn_locators.clear()
        unrelated.start(note)
        _submit(unrelated, note, "note", _publish(custody_root, b"Independent note"))
        assert _settle(unrelated, note, "note-settled") == "accepted"
        source.write_bytes(raw)

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        render = bind(store, "image")
        metadata = export_private_outcome(store, "sensor", owner_policy=PRIVATE_METADATA)
        dispositions = cast(list[dict[str, object]], metadata["decisions"])
        assert {item["owner_decision"] for item in dispositions if "owner_decision" in item} == {"accepted", "rejected"}
        usages = cast(list[dict[str, object]], metadata["usage_history"])
        assert any(item["metric"] == "elapsed" and item["quantity"] == "2" for item in usages)
        assert cast(dict[str, object], metadata["coverage"])["complete_cost"] is None
        assert reject.reason not in json.dumps(metadata)
        after_reopen = store.history("sensor")
        source.write_bytes(b"[0]")
        with pytest.raises(ValueError):
            render.request("image", work_unit="image", lease_seconds=20)
        source.write_bytes(raw)
        path = custody_root / report_artifact.locator
        # A pre-existing verified inode remains the only accepted local custody identity.
        can_read = False
        with pytest.raises(ValueError):
            render.request("image", work_unit="image", lease_seconds=20)
        can_read = True
        image_work = render.request("image", work_unit="image", lease_seconds=100)
        render.start(image_work)
        assert render.read_artifact_input(image_work, "report") == report_bytes
        assert render.read_artifact_input(image_work, "dataset") == dataset_bytes
        assert isinstance(render.read_artifact_input(image_work, "readings"), DriverFact)
        withdrawn_locators.add(report_artifact.locator)
        for name in ("dataset", "readings"):
            with pytest.raises(IntakeRefused, match="outside authorized custody"):
                render.read_artifact_input(image_work, name)
        withdrawn_locators.clear()
        image = _publish(custody_root, b"P1\n2 2\n0 1\n1 0\n")
        _submit(render, image_work, "image", image)
        assert _settle(render, image_work, "image-settled") == "accepted"
        assert len(store.load("sensor").satisfactions) == 4
        assert store.history("sensor")[: len(after_reopen)] == after_reopen
        assert review.calls == 6
        assert store.operation(dataset_work.claim.operation_id).attempts == 0
        render.control.release(image_work.claim, evidence="accepted image workspace settled")
        path.unlink()
        _publish(custody_root, report_bytes)
        with pytest.raises(IntakeRefused, match="replaced"):
            render.workspace.restore(image_work.attempt)

        changed = replace(
            plan, stages=(replace(plan.stages[0], method="Use a fresh aggregation method"), *plan.stages[1:])
        )
        proposal = render.application.propose_artifacts("sensor", "Synthetic sensor summary", changed)
        render.application.approve(proposal, decision_id="fixture-amendment", expires_at=deadline)

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        amended = bind(store, "amended-dataset", approval="fixture-amendment")
        with pytest.raises(IntakeRefused, match="specification differs"):
            amended.application.recover("fixture-go")
        assert store.find_operation(f"acceptance:{dataset_work.attempt.attempt_id}") is not None
        with pytest.raises(IntakeRefused):
            amended.decide_artifact(OWNER, dataset_work, vote)
        for blocked in ("report", "unrelated"):
            with pytest.raises(IntakeRefused, match="no ready obligation"):
                amended.request(f"amended-{blocked}", work_unit=blocked, lease_seconds=20)
        new_dataset = amended.request("amended-dataset", work_unit="dataset", lease_seconds=100)
        assert (
            new_dataset.attempt.remediation_of is None
            and new_dataset.attempt.spec_digest != dataset_work.attempt.spec_digest
        )
        amended.start(new_dataset)
        revised_bytes = b'{"sum":43,"type":"synthetic-dataset"}'
        _submit(amended, new_dataset, "dataset", _publish(custody_root, revised_bytes))
        assert _settle(amended, new_dataset, "amendment-settled") == "awaiting_owner_acceptance"
        with pytest.raises(IntakeRefused, match="no ready obligation"):
            amended.request("amended-premature-report", work_unit="report", lease_seconds=20)
        assert (
            amended.decide_artifact(OWNER, new_dataset, decision(store, amended, new_dataset, "amendment-vote", True))
            == "accepted"
        )
        next_report = bind(store, "amended-report", approval="fixture-amendment")
        updated_report = next_report.request("amended-report", work_unit="report", lease_seconds=20)
        next_report.start(updated_report)
        assert next_report.read_artifact_input(updated_report, "dataset") == revised_bytes
        assert store.load("sensor").state("unrelated").satisfaction_id == f"accepted:{note.attempt.attempt_id}"


@pytest.mark.parametrize("change", ["digest", "missing", "symlink", "hardlink", "permission", "mutable", "scope"])
def test_local_custody_refuses_unqualified_object(tmp_path: Path, change: str) -> None:
    (tmp_path / "sha256").mkdir()
    artifact = _publish(tmp_path, b"synthetic bytes")
    path = tmp_path / artifact.locator
    if change == "digest":
        path.chmod(0o644)
        path.write_bytes(b"different bytes")
        path.chmod(0o444)
    elif change in {"missing", "symlink"}:
        path.unlink()
        if change == "symlink":
            outside = tmp_path / "outside"
            outside.write_bytes(b"synthetic bytes")
            path.symlink_to(outside)
    elif change == "hardlink":
        (tmp_path / "alias").hardlink_to(path)
    elif change == "permission":
        path.chmod(0)
    elif change == "mutable":
        path.chmod(0o644)
    custody = LocalArtifactCustody(tmp_path, "fixture-custody", lambda _: change != "scope", digest_prefixes=("",))
    with pytest.raises(IntakeRefused):
        custody.read(artifact, retain=True)
