# SPDX-License-Identifier: Apache-2.0
"""Installed SDK journey with an external synthetic producer, custody and reviewer."""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

import pytest

from creatidy_kernel.adapters.artifact_workspace import (
    DescriptorWorkspace,
    LocalArtifactCustody,
    OrdinaryArtifactWorkspace,
)
from creatidy_kernel.adapters.local_context import LocalDocumentKnowledge
from creatidy_kernel.adapters.sqlite_store import OperationConflict, SQLiteProgramStore
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import AuthorityEnvelope, BudgetPolicy, DomainAction, PolicyReference
from creatidy_kernel.core.drivers import DriverBinding, DriverFact, DriverSubject
from creatidy_kernel.core.execution import OperationKey
from creatidy_kernel.core.external_artifacts import ExternalArtifact
from creatidy_kernel.core.intake import IntakeRefused, OwnerPolicy, digest, encode, object_from
from creatidy_kernel.core.ordinary import ArtifactPlan, ArtifactStage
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
from creatidy_kernel.ports.application import OwnerCandidateDecision
from creatidy_kernel.ports.ordinary import OrdinaryHandoff, OrdinaryProgram, OrdinaryWorkClient
from creatidy_kernel.ports.ownership import WorkOwnership
from creatidy_kernel.ports.verification import ReviewLookup, ReviewLookupStatus

pytest_plugins = ["test_sqlite_store"]

OWNER = Principal("owner", "owner")
WORKER = Principal("worker", "worker")
PROFILE = encode(
    {"harness": "kilo-pull", "provider": None, "model": None, "effort": None, "trust": "trusted_development"}
)


class Review:
    def __init__(self, deadline: int, clock: Callable[[], int]) -> None:
        self.authority_deadline = deadline
        self.clock = clock
        self.calls = 0
        self.unknown = False
        self.result: ProductReviewReceipt | None = None

    def dispatch(self, operation: OperationKey, request: ProductReviewRequest, *, fence: int) -> ProductReviewReceipt:
        assert fence > 0 and isinstance(request.subject, ExternalEvidenceSubject)
        self.calls += 1
        rejected = any(artifact.path == "report" for artifact in request.candidate.publication.artifacts.artifacts)
        changes = rejected and self.calls == 2
        self.result = ProductReviewReceipt(
            operation.operation_id,
            request.input_digest,
            request.subject,
            "cold-reviewer",
            f"cold-{self.calls}",
            ProductReviewVerdict.REQUEST_CHANGES if changes else ProductReviewVerdict.APPROVE,
            (Finding("report-format", "report-format", request.subject, "Use the approved report format"),)
            if changes
            else (),
            self.clock(),
            self.authority_deadline,
        )
        if self.unknown:
            raise TimeoutError("synthetic lost reply")
        return self.result

    def reconcile(self, operation: OperationKey, request_digest: str) -> ReviewLookup:
        result = self.result
        if (
            self.unknown
            or result is None
            or operation.request_digest != request_digest
            or result.review_id != operation.operation_id
        ):
            return ReviewLookup(ReviewLookupStatus.UNKNOWN)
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


def test_tracker_free_artifact_program(sqlite_tmp_path: Path) -> None:
    root = sqlite_tmp_path
    source_root, custody_root, workspaces = (root / name for name in ("sources", "custody", "workspaces"))
    for directory in (source_root, custody_root, workspaces):
        directory.mkdir(mode=0o700)
    (custody_root / "sha256").mkdir()
    source = source_root / "readings.json"
    source.write_bytes(b"[11,13,18]")
    selected = DriverSubject(
        DriverBinding(
            "knowledge", "local-documents", "1", "https://knowledge.example", "t", "n", "file-snapshot-v1", "read"
        ),
        "document",
        source.name,
        "sha256:" + digest(source.read_bytes()),
    )
    now = 100
    deadline = now + 200
    can_read = True

    def clock() -> int:
        return now

    def boot_clock() -> BootClockReading:
        return BootClockReading(now, now * 1_000_000_000, "synthetic-original-boot")

    knowledge = LocalDocumentKnowledge(selected.binding, source_root, clock, lambda _subject, _now: can_read)
    custody = LocalArtifactCustody(custody_root, "fixture-custody", lambda _: can_read)
    plan = ArtifactPlan(
        (
            ArtifactStage("dataset", "Aggregate pinned readings", (), ("readings",), ("dataset",), True),
            ArtifactStage("report", "Summarize the accepted dataset", ("dataset",), ("dataset",), ("report",), True),
            ArtifactStage(
                "image", "Render the accepted report", ("dataset", "report"), ("dataset", "report"), ("image",), False
            ),
            ArtifactStage("unrelated", "Produce an independent note", (), (), ("note",), False),
        ),
        (("readings", selected),),
    )
    ref = PolicyReference("fixture-external", "1", digest(b"fixture-policy-v1"))
    work = WorkBudgetPolicy(tuple((kind, 16) for kind in WorkKind), 8, 4_000_000)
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
        100,
        work_budget=work,
        project_budget=work,
        project_id="fixture-project",
    )
    review = Review(deadline, clock)
    checks_seen: list[ExternalEvidenceSubject] = []

    def verify(name: str, subject: ExternalEvidenceSubject, outputs: Mapping[str, bytes]) -> Evidence:
        assert name == "schema-v1" and outputs
        checks_seen.append(subject)
        return Evidence(
            f"schema:{subject.candidate_digest}",
            name,
            subject,
            "fixture-checker",
            "1",
            f"fixture:{subject.custody_manifest}",
            clock(),
            deadline,
            all(bool(item) for item in outputs.values()),
        )

    db = root / "state.db"

    def setup(store: SQLiteProgramStore, name: str, *, create: bool = True):
        owned = DescriptorWorkspace(workspaces, name, create=create)
        workspace = OrdinaryArtifactWorkspace(store, owned, custody, deadline, "schema-v1", verify)
        app = OrdinaryProgram(
            store,
            None,
            None,
            OWNER,
            policy,
            VerificationPolicy(ref, ("artifact_integrity", "schema-v1")),
            clock,
            execution_profile=PROFILE,
            artifact_binding=workspace.artifact_binding,
            knowledge=knowledge,
        )
        worker = WorkOwnership(store, WORKER, owned, mode=HandoffMode.PULL, profile=COOPERATIVE_PROFILE)
        control = WorkOwnership(store, OWNER, owned, mode=HandoffMode.PULL, profile=COOPERATIVE_PROFILE)
        return app, workspace, worker, control

    def bind(store: SQLiteProgramStore, name: str, *, create: bool = True) -> OrdinaryWorkClient:
        app, workspace, worker, control = setup(store, name, create=create)
        return app.client(app.recover("fixture-go"), WORKER, workspace, worker, control, review)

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
        client = app.client(approved, WORKER, workspace, worker, control, review)
        dataset_work = client.request("dataset", lease_seconds=100, work_unit="dataset")
        assert client.start(dataset_work) is None
        pinned = client.read_artifact_input(dataset_work, "readings")
        assert isinstance(pinned, DriverFact) and pinned.subject == selected
        raw = bytes.fromhex(str(object_from(pinned.native)["content_hex"]))
        dataset_bytes = encode({"sum": sum(json.loads(raw)), "type": "synthetic-dataset"})
        dataset = _publish(custody_root, dataset_bytes)
        _submit(client, dataset_work, "dataset", dataset)
        with pytest.raises(OwnershipConflict):
            client.report(dataset_work)
        assert _settle(client, dataset_work, "fixture-dataset-settled") == "awaiting_owner_acceptance"
        assert not store.load("sensor").satisfactions
        for blocked in ("dataset", "report"):
            with pytest.raises(IntakeRefused):
                client.request(f"blocked-{blocked}", work_unit=blocked, lease_seconds=20)
        before = store.history("sensor")
        vote = decision(store, client, dataset_work, "dataset-vote", True)

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        client = bind(store, "make-dataset", create=False)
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
        assert client.decide_artifact(OWNER, dataset_work, vote) == "accepted"
        assert client.decide_artifact(OWNER, dataset_work, vote) == "accepted"
        assert review.calls == 1 and len(checks_seen) == 1
        with pytest.raises(IntakeRefused):
            client.decide_artifact(OWNER, dataset_work, replace(vote, accept=False))

        report = bind(store, "report-first")
        report_work = report.request("report", work_unit="report", lease_seconds=100)
        report.start(report_work)
        assert report.read_artifact_input(report_work, "dataset") == dataset_bytes
        _submit(report, report_work, "report", _publish(custody_root, b"First synthetic report"))
        review.unknown = True
        assert _settle(report, report_work, "report-first-settled") == "review_unknown"
        assert report.report(report_work) == "review_unknown" and review.calls == 2
        unrelated = bind(store, "note")
        note = unrelated.request("note", work_unit="unrelated", lease_seconds=100)
        unrelated.start(note)
        review.unknown = False
        now += 61  # The original dispatch lease elapsed, not a new delivery authorization.
        assert report.report(report_work) == "rejected" and review.calls == 2
        report.control.release(report_work.claim, evidence="settled descriptor workspace retained")
        repair = bind(store, "report-repair")
        repaired = repair.request(
            "report-repair", work_unit="report", lease_seconds=100, remediation_of=report_work.attempt.attempt_id
        )
        repair.start(repaired)
        assert b"Use the approved report format" in repair.context(repaired)
        report_bytes = b"# Synthetic report\n\nSum: 42\n"
        _submit(repair, repaired, "report", _publish(custody_root, b"# Inferior owner-gated revision"))
        assert _settle(repair, repaired, "report-repair-settled") == "awaiting_owner_acceptance"
        with pytest.raises(OperationConflict):
            repair.decide_artifact(OWNER, repaired, decision(store, repair, repaired, vote.key, False))
        reject = decision(store, repair, repaired, "report-reject", False)
        assert repair.decide_artifact(OWNER, repaired, reject) == "rejected"
        assert repair.decide_artifact(OWNER, repaired, reject) == "rejected"
        assert repair.report(repaired) == "rejected"
        assert len(store.load("sensor").satisfactions) == 1
        repair.control.release(repaired.claim, evidence="owner-rejected settled descriptor retained")
        final_report = bind(store, "report-final")
        final_work = final_report.request(
            "report-final", work_unit="report", lease_seconds=100, remediation_of=repaired.attempt.attempt_id
        )
        final_report.start(final_work)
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

    with SQLiteProgramStore(db, boot_clock=boot_clock) as store:
        render = bind(store, "image")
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
        image = _publish(custody_root, b"P1\n2 2\n0 1\n1 0\n")
        _submit(render, image_work, "image", image)
        assert _settle(render, image_work, "image-settled") == "accepted"
        assert len(store.load("sensor").satisfactions) == 3
        assert store.history("sensor")[: len(after_reopen)] == after_reopen
        assert review.calls == 5
        assert store.operation(dataset_work.claim.operation_id).attempts == 0
        path.unlink()
        _publish(custody_root, report_bytes)
        with pytest.raises(IntakeRefused, match="replaced"):
            render.workspace.restore(image_work.attempt)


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
    custody = LocalArtifactCustody(tmp_path, "fixture-custody", lambda _: change != "scope")
    with pytest.raises(IntakeRefused):
        custody.read(artifact, retain=True)
