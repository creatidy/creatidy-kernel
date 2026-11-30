# SPDX-License-Identifier: Apache-2.0
"""Read-only local content-addressed custody and a descriptor-only pull workspace."""

import base64
import hashlib
import os
import re
import stat
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import cast

from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace, open_owned_directory
from creatidy_kernel.core.domain import AttemptSpec
from creatidy_kernel.core.execution import Artifact, ArtifactManifest, Candidate
from creatidy_kernel.core.external_artifacts import (
    EXTERNAL_REFERENCE,
    MAX_DESCRIPTOR_BYTES,
    MAX_OBJECT_BYTES,
    TOKEN,
    CustodyReceipt,
    ExternalArtifact,
    parse_submission,
)
from creatidy_kernel.core.intake import IntakeRefused, digest, encode, object_from
from creatidy_kernel.core.ownership import OwnershipConflict, WorkClaim
from creatidy_kernel.core.verification import Evidence, ExternalEvidenceSubject
from creatidy_kernel.ports.application import ExternalCollection
from creatidy_kernel.ports.ordinary import OrdinaryStore


class _ArtifactIntegrityMismatch(IntakeRefused):
    """An observed byte count or digest contradicts the exact descriptor."""


class _ArtifactAbsent(IntakeRefused):
    """The exact leaf is absent under the bound, available custody directory."""


class LocalArtifactCustody:
    """A host-authorized root. No writes, alias lookup, retention or publication API."""

    def __init__(
        self,
        root: Path,
        key: str,
        authorize: Callable[[ExternalArtifact], bool],
        *,
        digest_prefixes: tuple[str, ...],
        root_identity: tuple[int, int] | None = None,
        namespace_identity: tuple[int, int] | None = None,
    ) -> None:
        if not TOKEN.fullmatch(key) or not root.is_absolute() or root == Path("/"):
            raise ValueError("explicit local artifact custody required")
        self.root, self.key, self._authorize = root, key, authorize
        if (
            type(digest_prefixes) is not tuple
            or not digest_prefixes
            or any(type(prefix) is not str or not re.fullmatch(r"[0-9a-f]{0,64}", prefix) for prefix in digest_prefixes)
        ):
            raise ValueError("explicit local custody digest scope required")
        prefixes = sorted(set(digest_prefixes))
        self._digest_prefixes = tuple(
            prefix for i, prefix in enumerate(prefixes) if not any(prefix.startswith(p) for p in prefixes[:i])
        )
        if (root_identity is None) != (namespace_identity is None) or any(
            type(pin) is not tuple or len(pin) != 2 or any(type(part) is not int or part < 0 for part in pin)
            for pin in (root_identity, namespace_identity)
            if pin is not None
        ):
            raise ValueError("invalid original custody root identity")
        self._identity, self.namespace_identity = (
            self._identities()
            if root_identity is None or namespace_identity is None
            else (root_identity, namespace_identity)
        )

    @property
    def root_identity(self) -> tuple[int, int]:
        """Original device/inode for host configuration; not a live custody witness."""
        return self._identity

    def _identities(self) -> tuple[tuple[int, int], tuple[int, int]]:
        fd = open_owned_directory(self.root)
        try:
            info = os.fstat(fd)
            objects = os.stat("sha256", dir_fd=fd, follow_symlinks=False)
            if not stat.S_ISDIR(objects.st_mode) or objects.st_dev != info.st_dev:
                raise IntakeRefused("external object or custody unavailable")
            return (info.st_dev, info.st_ino), (objects.st_dev, objects.st_ino)
        finally:
            os.close(fd)

    @property
    def binding(self) -> str:
        return digest(
            encode(
                [
                    "local-content-addressed-v3",
                    self.key,
                    str(self.root),
                    self._identity,
                    self.namespace_identity,
                    self._digest_prefixes,
                ]
            )
        )

    def _open(self, artifact: ExternalArtifact) -> int:
        root = open_owned_directory(self.root)
        try:
            info = os.fstat(root)
            if (info.st_dev, info.st_ino) != self._identity:
                raise IntakeRefused("external custody root changed")
            objects = os.open("sha256", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
            try:
                namespace = os.fstat(objects)
                if (namespace.st_dev, namespace.st_ino) != self.namespace_identity:
                    raise IntakeRefused("external object or custody unavailable: namespace changed")
                try:
                    return os.open(artifact.sha256, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=objects)
                except FileNotFoundError as error:
                    # Do not promote absence from a detached directory to exact leaf absence.
                    present_root = open_owned_directory(self.root)
                    try:
                        current = os.stat("sha256", dir_fd=present_root, follow_symlinks=False)
                        if not os.path.samestat(os.fstat(present_root), info) or not os.path.samestat(
                            current, os.fstat(objects)
                        ):
                            raise IntakeRefused("external object or custody unavailable") from error
                    finally:
                        os.close(present_root)
                    if self._authorize(artifact) is not True:
                        raise IntakeRefused("external artifact read rights were withdrawn") from error
                    raise _ArtifactAbsent("external object or custody unavailable: exact object absent") from error
            finally:
                os.close(objects)
        finally:
            os.close(root)

    @staticmethod
    def _stamp(info: os.stat_result) -> tuple[int, ...]:
        return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def read(self, artifact: ExternalArtifact, *, retain: bool = False) -> tuple[CustodyReceipt, bytes]:
        """Verify the exact content-addressed read; optionally return these same bytes, not a path."""
        if (
            artifact.custody != self.key
            or not artifact.sha256.startswith(self._digest_prefixes)
            or self._authorize(artifact) is not True
        ):
            raise IntakeRefused("external artifact is outside authorized custody")
        try:
            fd = self._open(artifact)
            try:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or not info.st_mode & 0o444
                    or info.st_mode & 0o222
                    or info.st_dev != self._identity[0]
                ):
                    raise IntakeRefused("external artifact is not an accessible finalized single-link object")
                identity = self._stamp(info)
                sha = hashlib.sha256()
                chunks: list[bytes] = []
                read = 0
                while chunk := os.read(fd, min(65536, artifact.size - read + 1)):
                    read += len(chunk)
                    if read > artifact.size:
                        break
                    sha.update(chunk)
                    if retain:
                        chunks.append(chunk)
                if self._authorize(artifact) is not True:
                    raise IntakeRefused("external artifact read rights were withdrawn")
                current = self._open(artifact)
                try:
                    if self._stamp(os.fstat(fd)) != identity or self._stamp(os.fstat(current)) != identity:
                        raise IntakeRefused("external artifact was changed or replaced during the exact read")
                finally:
                    os.close(current)
                if read != artifact.size or sha.hexdigest() != artifact.sha256:
                    raise _ArtifactIntegrityMismatch("external artifact digest or byte length differs")
                return CustodyReceipt(artifact, self.binding, identity), b"".join(chunks)
            finally:
                os.close(fd)
        except OSError as error:
            raise IntakeRefused("external object or custody unavailable") from error


class DescriptorWorkspace(LocalOwnedWorkspace):
    """Only the small candidate reference document may enter ownership snapshots."""

    def __init__(self, parent: Path, name: str, *, create: bool = False) -> None:
        super().__init__(parent, name, create=create, max_bytes=MAX_DESCRIPTOR_BYTES)

    @staticmethod
    def submission(snapshot: bytes) -> tuple[str, dict[str, ExternalArtifact]] | None:
        entries = cast(list[dict[str, object]], object_from(snapshot)["entries"])
        if not entries:
            return None
        if (
            len(entries) != 1
            or entries[0].get("path") != "external-outputs.json"
            or type(entries[0].get("bytes")) is not str
        ):
            raise OwnershipConflict("artifact workspace accepts only external-outputs.json metadata")
        return parse_submission(base64.b64decode(cast(str, entries[0]["bytes"]), validate=True))

    def capture(self) -> tuple[str, bytes]:
        subject, snapshot = super().capture()
        self.submission(snapshot)
        return subject, snapshot


class OrdinaryArtifactWorkspace:
    def __init__(
        self,
        store: OrdinaryStore,
        owned: DescriptorWorkspace,
        custody: LocalArtifactCustody,
        deadline: int,
        checks_reference: str,
        verify: Callable[[str, ExternalEvidenceSubject, Mapping[str, bytes]], Evidence | None],
    ) -> None:
        if owned.path.is_relative_to(custody.root) or custody.root.is_relative_to(owned.path):
            raise ValueError("descriptor workspace and external custody must be disjoint")
        if not TOKEN.fullmatch(checks_reference):
            raise ValueError("explicit versioned trusted checks reference required")
        self._store, self._owned, self._custody = store, owned, custody
        self._deadline, self._checks_reference, self._verify = deadline, checks_reference, verify

    @property
    def artifact_binding(self) -> str:
        return digest(encode([self._custody.binding, self._checks_reference]))

    @property
    def authority_deadline(self) -> int:
        return self._deadline

    @property
    def reference(self) -> str:
        return self._owned.resource.key

    def initialize(self, attempt: AttemptSpec, check_current: Callable[[], None]) -> str:
        check_current()
        self.restore(attempt)
        subject, snapshot = self._owned.capture()
        if self._owned.submission(snapshot) is not None:
            raise IntakeRefused("new artifact handoff requires an empty descriptor workspace")
        check_current()
        key = f"ordinary-workspace:{attempt.attempt_id}"
        proof: dict[str, object] = {
            "version": 1,
            "kind": "artifact-descriptor-preparation",
            "attempt": attempt.digest,
            "prepared_subject": subject,
            "binding": self.artifact_binding,
        }
        self._store.intent(key, key, proof)
        self._store.finalize_artifact(key, "prepared", encode(proof))
        return subject

    def restore(self, attempt: AttemptSpec) -> None:
        self._read_predecessors(attempt, None)

    def read_artifact_input(self, attempt: AttemptSpec, name: str) -> bytes:
        data = self._read_predecessors(attempt, name)
        if data is None:
            raise IntakeRefused("no authorized external predecessor for this named input")
        return data

    def _read_predecessors(self, attempt: AttemptSpec, retain_name: str | None) -> bytes | None:
        if attempt.workspace_reference != self.reference:
            raise IntakeRefused("Attempt descriptor workspace differs")
        program = self._store.load(attempt.program_id)
        if (
            program.spec.digest != attempt.spec_digest
            or program.resolved_inputs(attempt.work_unit_id) != attempt.effective_inputs
        ):
            raise IntakeRefused("current exact predecessor inputs required")
        data = None
        checked: set[str] = set()
        for item in attempt.effective_inputs:
            if item.source_kind == "predecessor":
                fact = next((fact for fact in program.satisfactions if fact.reference_id == item.satisfaction_id), None)
                if fact is None or fact.work_unit_id != item.source_work_unit_id or item.output_name != item.name:
                    raise IntakeRefused("accepted artifact provenance unavailable")
                retain = item.name == retain_name
                observed = self._read_accepted_output(fact.source_attempt_id, item.name, item.reference, retain=retain)
                checked.add(fact.work_unit_id)
                if retain:
                    data = observed
        for predecessor in program.spec.work_unit(attempt.work_unit_id).dependencies:
            if predecessor in checked:
                continue
            selected = program.state(predecessor).satisfaction_id
            fact = next((fact for fact in program.satisfactions if fact.reference_id == selected), None)
            if fact is None or fact.work_unit_id != predecessor or not fact.output_bindings:
                raise IntakeRefused("accepted artifact provenance unavailable")
            for output in fact.output_bindings:
                self._read_accepted_output(fact.source_attempt_id, output.name, output.reference, retain=False)
        return data

    def _read_accepted_output(self, source_attempt_id: str, name: str, reference: str, *, retain: bool) -> bytes:
        operation = self._store.operation(f"acceptance:{source_attempt_id}")
        acceptance = cast(dict[str, object], object_from(operation.request_json.encode())["request"])
        manifest = self._store.artifact(f"runtime:{source_attempt_id}", "external-custody-manifest")
        row = cast(dict[str, dict[str, object]], object_from(manifest)["outputs"]).get(name)
        if (
            row is None
            or acceptance.get("custody_manifest") != digest(manifest)
            or reference != EXTERNAL_REFERENCE + digest(encode(row))
        ):
            raise IntakeRefused("predecessor descriptor differs from exact acceptance")
        receipt, data = self._custody.read(ExternalArtifact.parse(row["descriptor"]), retain=retain)
        if receipt.payload != row:
            raise IntakeRefused("accepted external artifact was replaced or custody changed")
        return data

    def _candidate_manifest(self, attempt: AttemptSpec, claim: WorkClaim) -> tuple[dict[str, ExternalArtifact], str]:
        snapshot = self._store.artifact(claim.operation_id, "ownership-candidate")
        if claim.attempt != attempt:
            raise IntakeRefused("external submission differs from authenticated producing Attempt")
        return self._submission_outputs(attempt, snapshot, retained=True), digest(snapshot)

    def validate_submission(self, attempt: AttemptSpec, snapshot: bytes) -> None:
        self._submission_outputs(attempt, snapshot)

    def _submission_outputs(
        self, attempt: AttemptSpec, snapshot: bytes, *, retained: bool = False
    ) -> dict[str, ExternalArtifact]:
        submission = self._owned.submission(snapshot)
        if submission is None or submission[0] != attempt.digest:
            raise IntakeRefused("external submission differs from authenticated producing Attempt")
        outputs = submission[1]
        if (
            not retained
            and frozenset(outputs) != self._store.load(attempt.program_id).spec.work_unit(attempt.work_unit_id).outputs
        ):
            raise IntakeRefused("exact declared named outputs and bounded collection required")
        if sum(item.size for item in outputs.values()) > MAX_OBJECT_BYTES:
            raise IntakeRefused("exact declared named outputs and bounded collection required")
        return outputs

    def _candidate(self, attempt: AttemptSpec, receipts: Mapping[str, object]) -> Candidate:
        manifest = ArtifactManifest(
            self.reference, tuple(Artifact(name, digest(encode(receipts[name]))) for name in sorted(receipts))
        )
        return Candidate(attempt.attempt_id, attempt.digest, manifest)

    def retained_candidate(self, attempt: AttemptSpec, claim: WorkClaim) -> tuple[Candidate, str] | None:
        """Recover the exact descriptor subject for lookup, not proof of current custody."""
        raw = self._store.find_artifact(claim.operation_id, "external-custody-manifest")
        if raw is None:
            if self._store.find_artifact(claim.operation_id, "ownership-candidate") is None:
                return None
            outputs, submission = self._candidate_manifest(attempt, claim)
            return self._candidate(attempt, {name: item.payload for name, item in outputs.items()}), submission
        value = object_from(raw)
        outputs, submission = self._candidate_manifest(attempt, claim)
        rows = object_from(encode(value.get("outputs")))
        if (
            value
            != {
                "version": 1,
                "attempt": attempt.digest,
                "producer": claim.claimant,
                "submission": submission,
                "outputs": rows,
            }
            or set(rows) != set(outputs)
            or any(object_from(encode(rows[name])).get("descriptor") != item.payload for name, item in outputs.items())
        ):
            raise IntakeRefused("retained custody manifest differs from the exact Attempt submission")
        return self._candidate(attempt, rows), digest(raw)

    def collect(self, attempt: AttemptSpec, claim: WorkClaim) -> tuple[Candidate, ExternalCollection]:
        outputs, submission = self._candidate_manifest(attempt, claim)
        receipts = {name: self._custody.read(item)[0] for name, item in outputs.items()}
        rows = {name: item.payload for name, item in receipts.items()}
        raw = encode(
            {
                "version": 1,
                "attempt": attempt.digest,
                "producer": claim.claimant,
                "submission": submission,
                "outputs": rows,
            }
        )
        key = digest(raw)
        self._store.finalize_artifact(claim.operation_id, "external-custody-manifest", raw)
        candidate = self._candidate(attempt, rows)
        bound = tuple((name, name) for name in sorted(outputs))
        return candidate, ExternalCollection(
            candidate.artifacts,
            key,
            bound,
            _ExternalChecks(self, self._custody, self._store, self._verify, receipts, key, attempt),
        )

    def retained_output_lost(self, attempt: AttemptSpec, claim: WorkClaim) -> bool:
        if self.retained_candidate(attempt, claim) is None:
            return False
        raw = self._store.find_artifact(claim.operation_id, "external-custody-manifest")
        rows = None if raw is None else object_from(encode(object_from(raw)["outputs"]))
        outputs, _ = self._candidate_manifest(attempt, claim)
        for name, item in outputs.items():
            try:
                receipt, _ = self._custody.read(item)
            except (_ArtifactIntegrityMismatch, _ArtifactAbsent):
                return True
            if rows is not None and receipt.payload != rows[name]:
                return True
        return False

    def recheck_collection(self, attempt: AttemptSpec, collection: ExternalCollection) -> None:
        self.restore(attempt)
        checks = collection.checks
        if not isinstance(checks, _ExternalChecks) or checks.workspace is not self or checks.attempt != attempt:
            raise IntakeRefused("exact trusted collection unavailable")
        checks.read(retain=False)


class _ExternalChecks:
    def __init__(
        self,
        workspace: OrdinaryArtifactWorkspace,
        custody: LocalArtifactCustody,
        store: OrdinaryStore,
        verify: Callable[[str, ExternalEvidenceSubject, Mapping[str, bytes]], Evidence | None],
        receipts: dict[str, CustodyReceipt],
        subject: str,
        attempt: AttemptSpec,
    ) -> None:
        self.workspace, self.receipts, self.subject, self.attempt = workspace, receipts, subject, attempt
        self.custody, self.store, self.verify = custody, store, verify

    def read(self, *, retain: bool) -> dict[str, bytes]:
        result: dict[str, bytes] = {}
        for name, expected in self.receipts.items():
            receipt, data = self.custody.read(expected.descriptor, retain=retain)
            if receipt != expected:
                raise _ArtifactIntegrityMismatch("candidate external artifact was replaced")
            result[name] = data
        return result

    def check(self, name: str, subject: ExternalEvidenceSubject) -> Evidence | None:
        if (subject.custody_manifest, subject.attempt_digest) != (
            self.subject,
            self.attempt.digest,
        ):
            return None
        try:
            data = self.read(retain=name != "artifact_integrity")
        except (_ArtifactIntegrityMismatch, _ArtifactAbsent):
            return None  # Confirmed invalidity, not an unavailable custody path.
        if name == "artifact_integrity":
            now = self.store.work_decision_time(self.attempt.program_id)
            return Evidence(
                f"custody:{self.subject}",
                name,
                subject,
                "artifact-custody",
                "local-content-addressed-v1",
                "sha256:" + self.subject,
                now,
                self.workspace.authority_deadline,
                True,
            )
        return self.verify(name, subject, MappingProxyType(data))
