# SPDX-License-Identifier: Apache-2.0
"""Installed real pinned-base reader versus the new authority schema, offline only."""

import hashlib
import importlib.metadata
import io
import json
import os
import sqlite3
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

PINNED_BASE_ID = "e2348656238a2ff9a3244868e2beb543d86f15a5"  # Exact public Git object ID, not a credential.
PINNED_PRECLOCK_ID = "23a28e31c17018acb9900efeed2da1b9b03330cf"  # Published schema-3 public Git object ID.
PINNED_PREOWNERSHIP_ID = "b11aae420517b14bbb4d85c84f9a0d82c14446c6"  # Published schema-4 public Git object ID.
PINNED_INITIAL_OWNERSHIP_ID = "b9aae79d36e1a1ece046dd565a07be028c8f865a"  # Original PR110 schema-5 record producer.
PINNED_PREQUALIFICATION_ID = "3aa2b8f0232892ddfc61545bff7c646176253628"  # Exact schema-5 prequalification producer.
PINNED_PRE_ACCEPTANCE_ID = "88d59fcd594cbf7fd529971a12139628bef9b6a5"  # Exact public Git object ID.
PINNED_PRE_PUBLICATION_ID = "3ebd84a28c6c3bfcf6ed7f4b1937fc425ae05b13"  # Exact public Git object ID.
PINNED_PRE_WORKSPACE_ID = "397ee0cb6a11f0638b9b19f48076f34d1d1c69b1"  # Exact public schema-5 pathname-only producer.
PINNED_PRE_ORDINARY_ID = "b1c9ffca16f06596e5c3afdca3b9893cf7422d8d"  # Exact integrated pre-ordinary reader.
PINNED_SCHEMA6_ID = "1bcb052e527933b7b2f419ac76017f2d20e88a1e"  # Exact pre-qualified schema-6 reader.
PINNED_SCHEMA7_ID = "70a86a4c3291342b3bd704b6e588c9dbd4c839e3"  # Exact pre-artifact reader.
ROOT = Path(__file__).resolve().parents[1]


def install_pinned_reader(directory: Path, *, commit_id: str = PINNED_BASE_ID) -> Path:
    """Build the actual public base, never a simulated legacy validator or another checkout."""
    resolved = subprocess.run(
        ["git", "rev-parse", f"{commit_id}^{{commit}}"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    if resolved.stdout.strip() != commit_id:
        raise RuntimeError("pinned public base object unavailable")
    configured = os.environ.get("CREATIDY_TEST_READER_CACHE")
    if configured is not None:
        import fcntl

        cache = Path(configured).resolve(strict=True)
        if not cache.is_dir():
            raise RuntimeError("pinned reader cache must be an existing run-private directory")
        uv_version = subprocess.run(["uv", "--version"], check=True, capture_output=True, text=True).stdout.strip()
        identity = {
            "commit": commit_id,
            "python": str(Path(sys.executable).resolve(strict=True)),
            "version": sys.version,
            "platform": sysconfig.get_platform(),
            "uv": uv_version,
            "builder": {
                name: importlib.metadata.version(name)
                for name in ("hatchling", "packaging", "pathspec", "pluggy", "trove-classifiers")
            },
        }
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        with (cache / f"{key}.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            entry = cache / key
            marker = entry / "complete.json"
            if not entry.exists():
                entry.mkdir(mode=0o700)
                python = _build_pinned_reader(entry, commit_id)
                marker.write_text(json.dumps(identity, sort_keys=True), encoding="utf-8")
            elif not marker.is_file() or json.loads(marker.read_text(encoding="utf-8")) != identity:
                raise RuntimeError("pinned reader cache entry is incomplete or mismatched")
            else:
                python = entry / "legacy-venv/bin/python"
            (wheel,) = (entry / "dist").glob("*.whl")
            site = (
                entry / "legacy-venv/lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
            )
            with zipfile.ZipFile(wheel) as archive:
                for name in archive.namelist():
                    if name.startswith("creatidy_kernel/") and not name.endswith("/"):
                        if ".." in Path(name).parts:
                            raise RuntimeError("pinned reader wheel contains an unsafe package path")
                        if (site / name).read_bytes() != archive.read(name):
                            raise RuntimeError("pinned reader cache differs from its built wheel")
            if not python.is_file():
                raise RuntimeError("pinned reader cache interpreter is missing")
            return python
    return _build_pinned_reader(directory, commit_id)


def _build_pinned_reader(directory: Path, commit_id: str) -> Path:
    archive = subprocess.run(["git", "archive", "--format=tar", commit_id], cwd=ROOT, check=True, capture_output=True)
    source = directory / "source"
    source.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as contents:
        contents.extractall(source, filter="data")
    dist = directory / "dist"
    subprocess.run(
        [
            "uv",
            "build",
            "--wheel",
            "--no-sources",
            "--no-build-isolation",
            "--python",
            sys.executable,
            "--out-dir",
            str(dist),
        ],
        cwd=source,
        check=True,
    )
    environment = directory / "legacy-venv"
    subprocess.run(["uv", "venv", "--python", sys.executable, str(environment)], check=True)
    python = environment / "bin/python"
    wheel = next(dist.glob("*.whl"))
    subprocess.run(["uv", "pip", "install", "--python", str(python), "--no-deps", str(wheel)], check=True)
    return python


CREATE_LEGACY = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.reference import reference_spec
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
with SQLiteProgramStore(Path(sys.argv[1])) as store:
    assert store.startup_evidence.schema_version == (int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    store.create(reference_spec(), 'create')
    store.intent('legacy-evidence', 'legacy-evidence', {'synthetic': True})
    store.finalize_artifact('legacy-evidence', 'original', b'synthetic retained original bytes')
"""

INTERRUPT_UPGRADE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
original = SQLiteProgramStore._migrate_5_to_6
def interrupted(self):
    original(self)
    raise RuntimeError('synthetic interruption')
SQLiteProgramStore._migrate_5_to_6 = interrupted
try:
    SQLiteProgramStore(Path(sys.argv[1]))
except RuntimeError as error:
    assert str(error) == 'synthetic interruption'
else:
    raise AssertionError('upgrade interruption did not occur')
"""

INTERRUPT_SCHEMA7 = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
original = SQLiteProgramStore._migrate_6_to_7
def interrupted(self):
    original(self)
    raise RuntimeError('synthetic schema-7 interruption')
SQLiteProgramStore._migrate_6_to_7 = interrupted
try:
    SQLiteProgramStore(Path(sys.argv[1]))
except RuntimeError as error:
    assert str(error) == 'synthetic schema-7 interruption'
else:
    raise AssertionError('schema-7 interruption did not occur')
"""

OPEN_CURRENT = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
with SQLiteProgramStore(Path(sys.argv[1])) as store:
    assert store.startup_evidence.schema_version == 8
    assert store.artifact('legacy-evidence', 'original') == b'synthetic retained original bytes'
"""

CREATE_ACCEPTED_GIT = """
import sys
from dataclasses import replace
from pathlib import Path
from creatidy_kernel.adapters.fixed_allocator import FixedAllocator
from creatidy_kernel.adapters.reference import (
    POLICY, DurableReferenceRuntime, ReferenceCollector, prepare_reference_directory,
    reference_commit, reference_git, reference_request, reference_spec,
)
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import ActivateProgram
from creatidy_kernel.core.execution import TrustMode, WorkspaceHandle, WorkspaceSpec
from creatidy_kernel.core.resources import Allocation
from creatidy_kernel.core.verification import EvidenceSubject, ProductReviewReceipt, ProductReviewVerdict
from creatidy_kernel.core.work_budget import WorkBudgetPolicy
from creatidy_kernel.ports.application import advance_work_unit

class Reviewer:
    def dispatch(self, operation, request, *, fence):
        assert operation.operation_id.startswith('product-review:') and fence == 1
        assert type(request.subject) is EvidenceSubject
        return ProductReviewReceipt('historical-review', request.input_digest, request.subject,
            'offline-reviewer', 'offline-cold-session', ProductReviewVerdict.APPROVE, (), 100, 105)

    def reconcile(self, operation, request_digest):
        raise AssertionError('unexpected review reconciliation during fixture creation')

path = Path(sys.argv[1])
repository = prepare_reference_directory(path.parent)
base = reference_commit(repository, b'')
def clock():
    return BootClockReading(100, 1000000000, 'installed-schema-7-boot')

with (
    SQLiteProgramStore(path, boot_clock=clock) as store,
    SQLiteProgramStore(path.parent / 'runtime.sqlite3', boot_clock=clock) as runtime,
):
    assert store.startup_evidence.schema_version == 7
    budget = WorkBudgetPolicy.basic(2, 2, verifications=4, retained_bytes=65536)
    program = store.accept_work_budget(reference_spec(), 'create', 'offline-project', budget, budget, 110,
        records=(('reference:mode', {'mode': 'offline'}, None),))
    program = store.admit('reference', 'activate', ActivateProgram(program.revision, 'owner'))
    workspace = WorkspaceHandle('workspace:first', WorkspaceSpec(str(repository), base, (),
        'reference:v1', 'synthetic', TrustMode.TRUSTED_DEVELOPMENT))
    status = advance_work_unit(store, program, 'first',
        allocator=FixedAllocator(Allocation('fake', 'local', 'deterministic', frozenset({'reference'}),
            128, 'offline schema-7 fixture')),
        runtime=DurableReferenceRuntime(runtime), workspace=workspace,
        collector=ReferenceCollector(runtime, store, repository, base),
        policy=replace(POLICY, reviewer_required=True), now=100, product_reviewer=Reviewer())
    assert status == 'accepted', status
    head = reference_request(store, 'acceptance:reference:first')['head']

# Same accepted content and same base, but a genuinely different Git identity.
tree = reference_git(repository, 'rev-parse', f'{head}^{{tree}}')
print(reference_git(repository, 'commit-tree', tree, '-p', base, data=b'Different Git subject'))
"""

READ_ACCEPTED_GIT = """
import hashlib, json, sys
from dataclasses import asdict, replace
from pathlib import Path
from creatidy_kernel.adapters.reference import POLICY, reference_export, reference_git, reference_request
from creatidy_kernel.adapters.sqlite_codec import program_from_json
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.core.domain import StaleRevision, TrustedSatisfaction, WorkUnitStatus
from creatidy_kernel.core.execution import Artifact, ArtifactManifest, Candidate
from creatidy_kernel.core.verification import (
    AcceptedResult, CandidateResult, Evidence, EvidenceSubject, ProductReviewRequest, ProductReviewVerdict,
    admit_accepted, validate_product_review,
)
from creatidy_kernel.ports.verification import decode_product_review_receipt, product_review_operation_id

path, schema, changed_head = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
with SQLiteProgramStore(path) as store:
    assert store.startup_evidence.schema_version == schema
    attempt_id = 'reference:first'
    program = store.load('reference')
    attempt = program.attempt(attempt_id)
    assert program.state('first').status is WorkUnitStatus.SATISFIED
    satisfaction, = program.satisfactions
    assert satisfaction.source_attempt_id == attempt_id
    acceptance = reference_request(store, f'acceptance:{attempt_id}')
    assert set(acceptance) == {'base', 'head', 'manifest', 'name', 'operation'}
    assert acceptance['operation'] == f'runtime:{attempt_id}'
    raw = store.artifact(acceptance['operation'], acceptance['name'])
    assert acceptance['manifest'] == 'sha256:' + hashlib.sha256(raw).hexdigest()
    manifest = json.loads(raw)
    subject = EvidenceSubject(**manifest['subject'])
    repository = Path(subject.repository)
    assert repository == path.parent / 'repository'
    assert (subject.base_revision, subject.head_revision) == (acceptance['base'], acceptance['head'])
    assert subject.attempt_digest == attempt.spec.digest and subject.spec_digest == program.spec.digest
    proposal = manifest['candidate']
    workspace = proposal['publication']['artifacts']
    collected = ArtifactManifest(workspace['workspace_key'], tuple(Artifact(**a) for a in workspace['artifacts']))
    candidate = CandidateResult(proposal['candidate_id'], Candidate(attempt_id, attempt.spec.digest, collected),
        tuple(tuple(pair) for pair in proposal['outputs']))
    policy = replace(POLICY, reviewer_required=True)
    evidence = tuple(Evidence(**(row | {'subject': EvidenceSubject(**row['subject'])}))
        for row in manifest['evidence'])
    assert tuple(check.check for check in evidence) == ('exact-content', 'independent_review')
    request = ProductReviewRequest(candidate, subject, attempt_id, attempt.actor_id, policy.reference)
    review_id = product_review_operation_id(request)
    assert store.operation(review_id).status == 'accepted'
    receipt = decode_product_review_receipt(store.artifact(review_id, 'review-receipt'))
    assert type(receipt.subject) is EvidenceSubject and receipt.verdict is ProductReviewVerdict.APPROVE
    assert validate_product_review(request, receipt) == evidence[-1]

    # Revalidate against the actual pre-acceptance revision, not the already satisfied WorkUnit.
    prior = program_from_json(store.history('reference')[-2].facts_json)
    fact = TrustedSatisfaction(**(asdict(satisfaction) | {
        'output_bindings': satisfaction.output_bindings, 'record_order': 0,
    }))
    accepted = AcceptedResult(candidate, subject, evidence, policy.reference, fact)
    assert json.loads(json.dumps(asdict(accepted))) == manifest
    git = dict(repository=subject.repository, base_revision=subject.base_revision)
    assert admit_accepted(prior, accepted, collected, policy, **git,
        head_revision=subject.head_revision, now=100) == program
    if schema == 8:
        assert changed_head != subject.head_revision
        for head in (subject.head_revision, changed_head):
            assert reference_git(repository, 'rev-parse', f'{head}^') == subject.base_revision
        assert reference_git(repository, 'rev-parse', f'{changed_head}^{{tree}}') == reference_git(
            repository, 'rev-parse', f'{subject.head_revision}^{{tree}}')
        try:
            admit_accepted(prior, accepted, collected, policy, **git, head_revision=changed_head, now=100)
        except StaleRevision as error:
            assert str(error) == 'accepted result lacks current exact-subject evidence'
        else:
            raise AssertionError('historical acceptance authorized a changed Git head')
        assert validate_product_review(replace(request, subject=replace(subject, head_revision=changed_head)),
            receipt) is None

    print(json.dumps({'reference': reference_export(store), 'review': asdict(receipt)}, sort_keys=True))
"""

REFUSE_FUTURE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore, UnsupportedSQLiteConfiguration
try:
    SQLiteProgramStore(Path(sys.argv[1]))
except UnsupportedSQLiteConfiguration as error:
    assert 'newer than supported' in str(error)
else:
    raise AssertionError('future schema was accepted')
"""

OPEN_EMPTY = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
path = Path(sys.argv[1])
for _ in range(2):
    with SQLiteProgramStore(path) as store:
        assert store.startup_evidence.schema_version == 8
        assert store.operations() == ()
"""

REFUSE_UNVERSIONED = """
import sqlite3, sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore, UnsupportedSQLiteConfiguration
try:
    SQLiteProgramStore(Path(sys.argv[1]))
except (sqlite3.DatabaseError, UnsupportedSQLiteConfiguration):
    pass
else:
    raise AssertionError('unversioned nonempty state was accepted')
"""

CREATE_REFERENCE_RECEIPT = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.reference import run_reference, ReferenceInterrupted
try:
    run_reference(Path(sys.argv[1]), owner_approved=True, fault='receipt')
except ReferenceInterrupted:
    pass
else:
    raise AssertionError('expected original runtime receipt interruption')
"""

EXPORT_REFERENCE = """
import json, sys
from pathlib import Path
from creatidy_kernel.adapters.reference import export_reference
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
directory = Path(sys.argv[1])
export = export_reference(directory)
with SQLiteProgramStore(directory / 'kernel.sqlite3') as store:
    allocation_bytes = store.artifact('runtime:reference:first', 'allocation').hex()
print(json.dumps({'export':export,'allocation_bytes':allocation_bytes}, sort_keys=True))
"""

UPGRADE_AND_REVOKE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore, BackupBundle, UnsupportedSQLiteConfiguration
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import ActivateProgram, AttemptSpec, PrepareAttempt
from creatidy_kernel.core.work_budget import BudgetRefused, WorkBudgetPolicy
clock = lambda: BootClockReading(100, 1000000000, 'installed-synthetic-boot')
path = Path(sys.argv[1])
with SQLiteProgramStore(path, boot_clock=clock) as store:
    assert store.startup_evidence.schema_version == 8
    program = store.load('reference')
    assert store.artifact('legacy-evidence', 'original') == b'synthetic retained original bytes'
    policy = WorkBudgetPolicy.basic(1, 1, verifications=1, retained_bytes=1024)
    store.bind_work_budget('reference', 'synthetic-project', policy, policy, 110)
    program = store.admit('reference', 'activate', ActivateProgram(program.revision, 'owner'))
    attempt = AttemptSpec('installed-attempt', 'reference', 'first', program.spec.revision,
                          program.spec.digest, program.resolved_inputs('first'))
    store.admit_with_intent('reference', 'prepare', PrepareAttempt(program.revision, 'worker', attempt),
                           'runtime:installed-attempt', 'runtime:installed-attempt', {'attempt': attempt.digest})
    store.revoke_work_budget('reference', 'synthetic owner stop')
    before = store.work_budget_status('reference')
    bundle = store.backup(path.parent / 'schema-four-backup')
    assert bundle.schema_version == 8
restored = SQLiteProgramStore.restore_backup(bundle, path.parent / 'restored-four.sqlite3')
with SQLiteProgramStore(restored, boot_clock=clock) as store:
    assert store.work_budget_status('reference') == before
    assert store.artifact('legacy-evidence', 'original') == b'synthetic retained original bytes'
    try:
        store.claim('runtime:installed-attempt', now=100, lease_seconds=1)
    except BudgetRefused:
        pass
    else:
        raise AssertionError('restored revocation lost its dispatch fence')
    assert store.operation('runtime:installed-attempt').attempts == 0
old_schema = int(sys.argv[2]) if len(sys.argv) > 2 else 2
backups = list(path.parent.glob(path.name + ('.pre-schema-5-*' if old_schema == 4 else '.pre-schema-4-*')))
assert len(backups) == 1
import json
manifest = json.loads((backups[0] / 'manifest.json').read_text())
assert manifest['schema_version'] == old_schema
old_bundle = BackupBundle(backups[0], backups[0] / 'kernel.sqlite3', backups[0] / 'manifest.json',
                          manifest['database_sha256'], manifest['history_record_count'], old_schema)
restored = SQLiteProgramStore.restore_backup(old_bundle, path.parent / 'restored-original.sqlite3')
with SQLiteProgramStore(restored, boot_clock=clock) as store:
    assert store.startup_evidence.schema_version == 8
    assert not store.has_work_budget('reference')
    assert store.artifact('legacy-evidence', 'original') == b'synthetic retained original bytes'
"""

REFUSE_DOWNGRADE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore, UnsupportedSQLiteConfiguration
try:
    with SQLiteProgramStore(Path(sys.argv[1])) as store:
        store.claim('runtime:installed-attempt', now=100, lease_seconds=1)
        Path(sys.argv[2]).write_text('forbidden synthetic dispatch')
except UnsupportedSQLiteConfiguration as error:
    assert 'newer than supported' in str(error)
else:
    raise AssertionError('actual pinned old reader failed to refuse the new authority schema')
"""

CREATE_ORIGINAL_CLAIM = """
import json, sys
from pathlib import Path
from creatidy_kernel.adapters.reference import reference_spec
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import ActivateProgram, AttemptSpec, PrepareAttempt, ProgramSpec
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE, HandoffMode
from creatidy_kernel.core.work_budget import WorkBudgetPolicy
from creatidy_kernel.ports.ownership import WorkOwnership
directory, state = Path(sys.argv[1]), sys.argv[2]
parent = directory / 'workspaces'
parent.mkdir(mode=0o700)
tree = LocalOwnedWorkspace(parent, 'one', create=True)
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3', boot_clock=clock) as store:
    spec = reference_spec()
    program = store.create(spec, 'create')
    policy = WorkBudgetPolicy.basic(3,3,verifications=3,retained_bytes=4096)
    store.bind_work_budget('reference','project',policy,policy,110)
    program = store.admit('reference','activate',ActivateProgram(program.revision,'owner'))
    app = WorkOwnership(store,Principal('worker','worker'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    attempt = AttemptSpec('original','reference','first',program.spec.revision,program.spec.digest,
                          program.resolved_inputs('first'),workspace_reference=str(tree.path))
    original = app.claim('claim:original',program.revision,attempt,lease_seconds=5)
    print(json.dumps({'command_key':original.command_key,'claimant':original.claimant,
        'attempt':original.attempt.digest,'generation':original.generation,'mode':original.mode.value,
        'profile':original.profile,'resources':[(r.kind,r.key) for r in original.resources],
        'workspace_subject':original.workspace_subject,'expires_at':original.expires_at},sort_keys=True))
    app.quiesce(original,'client:exact-scope-quiescent')
    if state == 'edited':
        (tree.path / 'manual').write_bytes(b'synthetic manually retained bytes')
    elif state == 'retired':
        owner = WorkOwnership(store,Principal('owner','owner'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
        owner.cleanup(original,evidence='owner:exact-empty-retirement')
    elif state == 'conflict':
        other = ProgramSpec('generic',spec.objective,spec.work_units,spec.initial_inputs,spec.budget,spec.authority,
                            acceptance_criteria=spec.acceptance_criteria,policy_references=spec.policy_references)
        other_program = store.create(other,'create:generic')
        store.bind_work_budget('generic','project',policy,policy,110)
        other_program = store.admit('generic','activate:generic',ActivateProgram(other_program.revision,'owner'))
        competing = AttemptSpec('competing','generic','first',other.revision,other.digest,
                                other_program.resolved_inputs('first'),workspace_reference=str(tree.path))
        store.admit_with_intent('generic','prepare:competing',PrepareAttempt(other_program.revision,'worker',competing),
                               'runtime:competing','runtime:competing',{'attempt':competing.digest})
"""

REPLAY_ORIGINAL_CLAIM = """
import json, sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE, HandoffMode, OwnershipConflict
from creatidy_kernel.ports.ownership import WorkOwnership
directory, state = Path(sys.argv[1]), sys.argv[2]
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3', boot_clock=clock) as store:
    tree = LocalOwnedWorkspace(directory / 'workspaces','one')
    app = WorkOwnership(store,Principal('worker','worker'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    attempt = store.load('reference').attempt('original').spec
    original = app.claim('claim:original',1,attempt,lease_seconds=5)
    print(json.dumps({'command_key':original.command_key,'claimant':original.claimant,
        'attempt':original.attempt.digest,'generation':original.generation,'mode':original.mode.value,
        'profile':original.profile,'resources':[(r.kind,r.key) for r in original.resources],
        'workspace_subject':original.workspace_subject,'expires_at':original.expires_at},sort_keys=True))
    assert original.attempt == attempt and original.generation == 1 and original.expires_at == 105
    assert store.artifact(original.operation_id,'ownership-baseline')
    assert store.operation(original.operation_id).attempts == 0
    if state == 'conflict':
        for action in (lambda: app.submit(original), lambda: store.check_work_dispatch('runtime:competing'),
                       lambda: store.claim('runtime:competing',now=100,lease_seconds=1)):
            try:
                action()
            except OwnershipConflict:
                pass
            else:
                raise AssertionError('retained conflicting original work was treated as current authority')
        assert store.operation('runtime:competing').attempts == 0
"""


CREATE_LOGICAL_GENERIC = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.reference import reference_spec
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import (ActivateProgram, AttemptSpec, PrepareAttempt, StartAttempt, FinishAttempt,
                                        SatisfyWorkUnit, TrustedSatisfaction, InputBinding, ProgramSpec)
from creatidy_kernel.core.work_budget import WorkBudgetPolicy, WorkKind
directory = Path(sys.argv[1])
parent = directory / 'workspaces'
parent.mkdir(mode=0o700)
tree = LocalOwnedWorkspace(parent,'one',create=True)
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3',boot_clock=clock) as store:
    base = reference_spec()
    budget = WorkBudgetPolicy.basic(3,3,verifications=3,retained_bytes=16384,auxiliary=2)
    for name in ('reference','successor'):
        spec = ProgramSpec(name,base.objective,base.work_units,base.initial_inputs,base.budget,base.authority,
                           acceptance_criteria=base.acceptance_criteria,policy_references=base.policy_references)
        program = store.create(spec,'create:'+name)
        store.bind_work_budget(name,'project',budget,budget,110)
        store.admit(name,'activate:'+name,ActivateProgram(program.revision,'owner'))
    program = store.load('reference')
    attempt = AttemptSpec('generic','reference','first',program.spec.revision,program.spec.digest,
                          program.resolved_inputs('first'),workspace_reference=str(tree.path))
    program = store.admit_with_intent('reference','prepare',PrepareAttempt(program.revision,'worker',attempt),
                                     'runtime:generic','runtime:generic',{'attempt':attempt.digest})
    program = store.admit('reference','start',StartAttempt(program.revision,'worker','generic'))
    program = store.admit('reference','finish',FinishAttempt(program.revision,'worker','generic'))
    accepted = TrustedSatisfaction('logical:owned-group-stopped','reference','first',program.spec.revision,
        program.spec.digest,program.spec.work_unit_applicability_fingerprint('first'),'verifier','generic',
        tuple(InputBinding(name,'artifact:'+name) for name in sorted(program.spec.work_unit('first').outputs)))
    if len(sys.argv) > 2 and sys.argv[2] == 'logical-only':
        store.record_work_completion('runtime:generic','logical:terminal')
    else:
        store.admit('reference','accept',SatisfyWorkUnit(program.revision,'verifier',accepted))
        if len(sys.argv) > 2 and sys.argv[2] == 'pending-publication':
            store.budgeted_intent('reference','generic',WorkKind.AUXILIARY,'publish','publish',{'accepted':'logical:owned-group-stopped'})
"""

REFUSE_LOGICAL_REUSE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import AttemptSpec
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE,HandoffMode,OwnershipConflict
from creatidy_kernel.ports.ownership import WorkOwnership
directory = Path(sys.argv[1])
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3',boot_clock=clock) as store:
    tree = LocalOwnedWorkspace(directory / 'workspaces','one')
    app = WorkOwnership(store,Principal('worker','worker'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    program = store.load('successor')
    attempt = AttemptSpec('next','successor','first',program.spec.revision,program.spec.digest,
                          program.resolved_inputs('first'),workspace_reference=str(tree.path))
    try:
        app.claim('claim:next',program.revision,attempt,lease_seconds=5)
    except OwnershipConflict:
        pass
    else:
        raise AssertionError('logical acceptance became physical task/resource proof')
"""

REFUSE_QUALIFICATION_DOWNGRADE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import CorruptHistory,SQLiteProgramStore,UnsupportedSQLiteConfiguration
try:
    with SQLiteProgramStore(Path(sys.argv[1])):
        raise AssertionError('old reader ignored the logical/profile settlement distinction')
except (CorruptHistory, UnsupportedSQLiteConfiguration):
    pass
"""


CREATE_OWNED_PUBLICATION = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.reference import reference_spec
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import (ActivateProgram,AttemptSpec,StartAttempt,FinishAttempt,
                                        SatisfyWorkUnit,TrustedSatisfaction,InputBinding)
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE,HandoffMode
from creatidy_kernel.core.work_budget import WorkBudgetPolicy
from creatidy_kernel.ports.ownership import WorkOwnership
directory = Path(sys.argv[1])
parent = directory / 'workspaces'
parent.mkdir(mode=0o700)
tree = LocalOwnedWorkspace(parent,'one',create=True)
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3',boot_clock=clock) as store:
    program = store.create(reference_spec(),'create')
    budget = WorkBudgetPolicy.basic(3,3,verifications=3,retained_bytes=16384,auxiliary=3)
    store.bind_work_budget('reference','project',budget,budget,110)
    program = store.admit('reference','activate',ActivateProgram(program.revision,'owner'))
    worker = WorkOwnership(store,Principal('worker','worker'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    owner = WorkOwnership(store,Principal('owner','owner'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    attempt = AttemptSpec('publication-task','reference','first',program.spec.revision,program.spec.digest,
                          program.resolved_inputs('first'),workspace_reference=str(tree.path))
    claim = worker.claim('claim:publication-task',program.revision,attempt,lease_seconds=5)
    program = store.load('reference')
    program = store.admit('reference','start',StartAttempt(program.revision,'worker',attempt.attempt_id))
    worker.quiesce(claim,'client:exact-task-quiescent')
    worker.submit(claim)
    program = store.admit('reference','finish',FinishAttempt(program.revision,'worker',attempt.attempt_id))
    accepted = TrustedSatisfaction('accepted:publication','reference','first',program.spec.revision,program.spec.digest,
        program.spec.work_unit_applicability_fingerprint('first'),'verifier',attempt.attempt_id,
        tuple(InputBinding(name,'artifact:'+name) for name in sorted(program.spec.work_unit('first').outputs)))
    store.admit('reference','accept',SatisfyWorkUnit(program.revision,'verifier',accepted))
    owner.authorize_publication(claim,'owner-publication','owner-publication',{'accepted':'publication-task'})
"""

REFUSE_UNPROVEN_OWNER_AUTHORIZATION = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore,IdempotencyConflict
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE,HandoffMode
from creatidy_kernel.ports.ownership import WorkOwnership
directory = Path(sys.argv[1])
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3',boot_clock=clock) as store:
    tree = LocalOwnedWorkspace(directory / 'workspaces','one')
    owner = WorkOwnership(store,Principal('owner','owner'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    attempt = store.load('reference').attempt('publication-task').spec
    claim = store.find_work_claim('claim:publication-task','worker',1,attempt,HandoffMode.PULL,
                                  COOPERATIVE_PROFILE,(tree.resource,),5)
    assert claim is not None
    try:
        owner.authorize_publication(claim,'owner-publication','owner-publication',{'accepted':'publication-task'})
    except IdempotencyConflict:
        pass
    else:
        raise AssertionError('old AUX state was invented into an original owner authorization')
    assert not store.operations('work-budget:v1:ownership-publication:')
"""


REFUSE_UNBOUND_WORKSPACE = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import AttemptSpec
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE,HandoffMode,OwnershipConflict
from creatidy_kernel.ports.ownership import WorkOwnership
directory = Path(sys.argv[1])
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3',boot_clock=clock) as store:
    tree = LocalOwnedWorkspace(directory / 'workspaces','independent',create=True)
    app = WorkOwnership(store,Principal('worker','worker'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    program = store.load('successor')
    attempt = AttemptSpec('independent','successor','first',program.spec.revision,program.spec.digest,
                          program.resolved_inputs('first'),workspace_reference=str(tree.path))
    try:
        app.claim('claim:independent',program.revision,attempt,lease_seconds=5)
    except OwnershipConflict as error:
        assert 'identity/custody unknown' in str(error)
    else:
        raise AssertionError('old generic history was retrospectively bound to a current inode')
    assert not store.operations('work-budget:v1:ownership-workspace:')
"""


VERIFY_ORIGINAL_OWNED_ALIAS = """
import sys
from pathlib import Path
from creatidy_kernel.adapters.reference import reference_spec
from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
from creatidy_kernel.adapters.owned_workspace import LocalOwnedWorkspace
from creatidy_kernel.core.authority import Principal
from creatidy_kernel.core.deadlines import BootClockReading
from creatidy_kernel.core.domain import ActivateProgram,AttemptSpec,PrepareAttempt,ProgramSpec
from creatidy_kernel.core.ownership import COOPERATIVE_PROFILE,HandoffMode,OwnershipConflict,ResourceScope
from creatidy_kernel.core.work_budget import WorkBudgetPolicy
from creatidy_kernel.ports.ownership import WorkOwnership
directory = Path(sys.argv[1])
old, retained = directory / 'workspaces' / 'one', directory / 'workspaces' / 'retained'
clock = lambda: BootClockReading(100,1000000000,'synthetic-boot-a')
with SQLiteProgramStore(directory / 'kernel.sqlite3',boot_clock=clock) as store:
    original = store.load('reference')
    prior = store.operations()
    captured = store.artifact('runtime:original','ownership-baseline')
    recorded = store.find_work_claim('claim:original','worker',1,original.attempt('original').spec,
        HandoffMode.PULL,COOPERATIVE_PROFILE,(ResourceScope('workspace',str(old)),),5)
    assert recorded is not None
    base = reference_spec()
    policy = WorkBudgetPolicy.basic(3,3,verifications=3,retained_bytes=4096)
    for name in ('independent','competing'):
        spec = ProgramSpec(name,base.objective,base.work_units,base.initial_inputs,base.budget,base.authority,
            acceptance_criteria=base.acceptance_criteria,policy_references=base.policy_references)
        program = store.create(spec,'create:'+name)
        store.bind_work_budget(name,'project',policy,policy,110)
        store.admit(name,'activate:'+name,ActivateProgram(program.revision,'owner'))
    tree = LocalOwnedWorkspace(directory / 'workspaces','independent',create=True)
    app = WorkOwnership(store,Principal('worker','worker'),tree,mode=HandoffMode.PULL,profile=COOPERATIVE_PROFILE)
    program = store.load('independent')
    attempt = AttemptSpec('independent','independent','first',program.spec.revision,program.spec.digest,
        program.resolved_inputs('first'),workspace_reference=str(tree.path))
    claimed = app.claim('claim:independent',program.revision,attempt,lease_seconds=5)
    assert app.renew('renew:independent',claimed,lease_seconds=7) == 107
    for target in (old,retained,retained / 'child',old.parent):
        program = store.load('competing')
        attempt = AttemptSpec('unsafe','competing','first',program.spec.revision,program.spec.digest,
            program.resolved_inputs('first'),workspace_reference=str(target))
        before = store.operations()
        try:
            store.admit('competing','prepare:unsafe',PrepareAttempt(program.revision,'worker',attempt))
        except OwnershipConflict:
            pass
        else:
            raise AssertionError('prior original owned identity was ignored after aliasing')
        assert store.operations() == before
    assert store.load('reference') == original
    assert all(store.operation(item.operation_id) == item for item in prior)
    assert store.artifact('runtime:original','ownership-baseline') == captured
    assert len(store.operations('work-budget:v1:ownership-workspace:')) == 1
    assert (retained / 'manual').read_bytes() == b'synthetic manually retained bytes'
"""


def check_schema_fence(new_python: Path, fixture: Path, schema: int, pin: str) -> None:
    """Prove rollback, original bytes and refusal with the actual installed reader."""
    fixture.mkdir()
    old_python = install_pinned_reader(fixture, commit_id=pin)
    path = fixture / "synthetic.sqlite3"
    changed_head = ""
    if schema == 7:
        changed_head = subprocess.run(
            [str(old_python), "-I", "-c", CREATE_ACCEPTED_GIT, str(path)],
            cwd=fixture,
            check=True,
            stdout=subprocess.PIPE,
            text=True,
        ).stdout.strip()
    else:
        subprocess.run([str(old_python), "-I", "-c", CREATE_LEGACY, str(path), str(schema)], cwd=fixture, check=True)

    def read_git(python: Path, expected_schema: int) -> bytes:
        return subprocess.run(
            [str(python), "-I", "-c", READ_ACCEPTED_GIT, str(path), str(expected_schema), changed_head],
            cwd=fixture,
            check=True,
            stdout=subprocess.PIPE,
        ).stdout

    def artifact_bytes() -> dict[str, bytes]:
        return {blob.name: blob.read_bytes() for blob in fixture.joinpath(path.name + ".artifacts").iterdir()}

    original_artifacts = artifact_bytes()
    original_read = read_git(old_python, 7) if schema == 7 else None
    with closing(sqlite3.connect(path)) as original:
        before = tuple(original.iterdump())
    script = (
        INTERRUPT_SCHEMA7
        if schema == 6
        else INTERRUPT_SCHEMA7.replace("_migrate_6_to_7", "_migrate_7_to_8").replace("schema-7", "schema-8")
    )
    subprocess.run([str(new_python), "-I", "-c", script, str(path)], cwd=fixture, check=True)
    with closing(sqlite3.connect(path)) as interrupted:
        if (
            tuple(interrupted.iterdump()) != before
            or interrupted.execute("PRAGMA user_version").fetchone()[0] != schema
            or artifact_bytes() != original_artifacts
        ):
            raise RuntimeError("interrupted upgrade changed original state")
    if original_read is not None and read_git(old_python, 7) != original_read:
        raise RuntimeError("interrupted upgrade changed historical Git acceptance reads")
    backups = sorted(fixture.glob(path.name + f".pre-schema-{schema + 1}-*"))
    if len(backups) != 1:
        raise RuntimeError("upgrade did not retain the original backup")
    if original_read is None:
        subprocess.run([str(new_python), "-I", "-c", OPEN_CURRENT, str(path)], cwd=fixture, check=True)
    else:
        for phase in ("upgrade", "reopen"):
            if read_git(new_python, 8) != original_read:
                raise RuntimeError(f"schema-8 {phase} changed historical Git acceptance reads")
    if sorted(fixture.glob(path.name + f".pre-schema-{schema + 1}-*")) != backups:
        raise RuntimeError("upgrade did not reuse its backup")
    with closing(sqlite3.connect(path)) as upgraded:
        after = tuple(upgraded.iterdump())
        if (
            after != before
            or upgraded.execute("PRAGMA user_version").fetchone()[0] != 8
            or artifact_bytes() != original_artifacts
        ):
            raise RuntimeError("schema-8 upgrade changed original rows or artifact bytes")
    marker = fixture / "forbidden-effect"
    subprocess.run([str(old_python), "-I", "-c", REFUSE_DOWNGRADE, str(path), str(marker)], cwd=fixture, check=True)
    with closing(sqlite3.connect(path)) as refused:
        if (
            tuple(refused.iterdump()) != after
            or refused.execute("PRAGMA user_version").fetchone()[0] != 8
            or artifact_bytes() != original_artifacts
        ):
            raise RuntimeError(f"schema-{schema} reader changed schema-8 state")
    if marker.exists():
        raise RuntimeError(f"schema-{schema} reader dispatched after downgrade")
    if schema == 7:
        print("Installed schema-7 Git acceptance preserved across schema 8; changed head and downgrade refused.")


def main(new_python: Path, storage_root: Path, prepared_ordinary: Path | None = None) -> None:
    with tempfile.TemporaryDirectory(prefix="installed-schema-upgrade-", dir=storage_root) as value:
        directory = Path(value)
        check_schema_fence(new_python, directory / "schema-6", 6, PINNED_SCHEMA6_ID)
        check_schema_fence(new_python, directory / "schema-7", 7, PINNED_SCHEMA7_ID)
        for schema, commit_id in ((2, PINNED_BASE_ID), (3, PINNED_PRECLOCK_ID), (4, PINNED_PREOWNERSHIP_ID)):
            fixture = directory / f"schema-{schema}"
            fixture.mkdir()
            old_python = install_pinned_reader(fixture, commit_id=commit_id)
            path = fixture / "synthetic.sqlite3"
            subprocess.run(
                [str(old_python), "-I", "-c", CREATE_LEGACY, str(path), str(schema)], cwd=fixture, check=True
            )
            with closing(sqlite3.connect(path)) as original:
                history = original.execute("SELECT * FROM history").fetchall()
                admissions = original.execute("SELECT * FROM command_admissions").fetchall()
                original_dump = tuple(original.iterdump())
            subprocess.run([str(new_python), "-I", "-c", INTERRUPT_UPGRADE, str(path)], cwd=fixture, check=True)
            with closing(sqlite3.connect(path)) as interrupted:
                if (
                    tuple(interrupted.iterdump()) != original_dump
                    or interrupted.execute("PRAGMA user_version").fetchone()[0] != schema
                ):
                    raise RuntimeError("interrupted upgrade changed original state")
            backups_before = sorted(fixture.glob(path.name + ".pre-schema-*"))
            if len(backups_before) != (5 if schema in (2, 3) else 4):
                raise RuntimeError("interrupted upgrade failed to retain original backups")
            subprocess.run(
                [str(new_python), "-I", "-c", UPGRADE_AND_REVOKE, str(path), str(schema)], cwd=fixture, check=True
            )
            if sorted(fixture.glob(path.name + ".pre-schema-*")) != backups_before:
                raise RuntimeError("upgrade did not reuse the interrupted migration backups")
            with closing(sqlite3.connect(path)) as current:
                before = tuple(current.iterdump())
                if (
                    current.execute("SELECT * FROM history ORDER BY sequence LIMIT 1").fetchall() != history
                    or current.execute("SELECT * FROM command_admissions WHERE command_key = 'create'").fetchall()
                    != admissions
                ):
                    raise RuntimeError("migration rewrote original history/admission bytes")
            marker = fixture / "forbidden-effect"
            subprocess.run(
                [str(old_python), "-I", "-c", REFUSE_DOWNGRADE, str(path), str(marker)], cwd=fixture, check=True
            )
            with closing(sqlite3.connect(path)) as current:
                if (
                    tuple(current.iterdump()) != before
                    or current.execute("PRAGMA user_version").fetchone()[0] != 8
                    or current.execute("SELECT COUNT(*) FROM delivery_attempts").fetchone()[0] != 0
                ):
                    raise RuntimeError("downgraded reader changed protected records or dispatched")
            if marker.exists():
                raise RuntimeError("downgraded reader performed an effect")
            receipt = fixture / "receipt-journey"
            receipt.mkdir()
            subprocess.run(
                [str(old_python), "-I", "-c", CREATE_REFERENCE_RECEIPT, str(receipt)], cwd=fixture, check=True
            )
            before_export = subprocess.run(
                [str(old_python), "-I", "-c", EXPORT_REFERENCE, str(receipt)],
                cwd=fixture,
                check=True,
                capture_output=True,
            ).stdout
            after_export = subprocess.run(
                [str(new_python), "-I", "-c", EXPORT_REFERENCE, str(receipt)],
                cwd=fixture,
                check=True,
                capture_output=True,
            ).stdout
            import json

            before_payload = json.loads(before_export)
            after_payload = json.loads(after_export)
            before_attempt = before_payload["export"]["attempts"][0]
            after_attempt = after_payload["export"]["attempts"][0]
            if (
                before_attempt["attempt"] != after_attempt["attempt"]
                or before_attempt["allocation"] != after_attempt["allocation"]
                or before_payload["allocation_bytes"] != after_payload["allocation_bytes"]
                or before_attempt["operation"] != after_attempt["operation"]
                or not before_attempt["operation"]["accepted_reference"]
            ):
                raise RuntimeError("installed migration changed original Attempt, allocation or runtime handle")
        future = directory / "future"
        future.mkdir()
        empty = future / "unversioned.sqlite3"
        with closing(sqlite3.connect(empty)) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != 0:
                raise RuntimeError("empty database unexpectedly has a schema version")
        subprocess.run([str(new_python), "-I", "-c", OPEN_EMPTY, str(empty)], cwd=future, check=True)
        unversioned = future / "unversioned-nonempty.sqlite3"
        subprocess.run([str(new_python), "-I", "-c", CREATE_LEGACY, str(unversioned), "8"], cwd=future, check=True)
        with closing(sqlite3.connect(unversioned)) as connection:
            connection.execute("PRAGMA user_version=0")
            connection.commit()
            before = tuple(connection.iterdump())
        subprocess.run([str(new_python), "-I", "-c", REFUSE_UNVERSIONED, str(unversioned)], cwd=future, check=True)
        with closing(sqlite3.connect(unversioned)) as connection:
            if tuple(connection.iterdump()) != before or connection.execute("PRAGMA user_version").fetchone()[0] != 0:
                raise RuntimeError("unversioned nonempty refusal changed original records")
        path = future / "future.sqlite3"
        subprocess.run([str(new_python), "-I", "-c", CREATE_LEGACY, str(path), "8"], cwd=future, check=True)
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("PRAGMA user_version=999")
            connection.commit()
            before = tuple(connection.iterdump())
        subprocess.run([str(new_python), "-I", "-c", REFUSE_FUTURE, str(path)], cwd=future, check=True)
        with closing(sqlite3.connect(path)) as connection:
            if tuple(connection.iterdump()) != before or connection.execute("PRAGMA user_version").fetchone()[0] != 999:
                raise RuntimeError("future-schema refusal changed original records")
        original = directory / "original-ownership"
        original.mkdir()
        old_python = install_pinned_reader(original, commit_id=PINNED_INITIAL_OWNERSHIP_ID)
        for state in ("edited", "retired", "conflict"):
            fixture = original / state
            fixture.mkdir()
            original_claim = subprocess.run(
                [str(old_python), "-I", "-c", CREATE_ORIGINAL_CLAIM, str(fixture), state],
                cwd=fixture,
                check=True,
                capture_output=True,
            ).stdout
            path = fixture / "kernel.sqlite3"
            with closing(sqlite3.connect(path)) as current:
                before = tuple(current.iterdump())
            replayed_claim = subprocess.run(
                [str(new_python), "-I", "-c", REPLAY_ORIGINAL_CLAIM, str(fixture), state],
                cwd=fixture,
                check=True,
                capture_output=True,
            ).stdout
            if original_claim != replayed_claim:
                raise RuntimeError("migration changed original grant or expiry")
            if state != "conflict":
                with closing(sqlite3.connect(path)) as current:
                    upgraded = tuple(current.iterdump())
                    if tuple(line for line in upgraded if "ordinary_preparation_contract" not in line) != before:
                        raise RuntimeError("schema-6 migration rewrote original claim/history/clock rows")
                subprocess.run(
                    [str(new_python), "-I", "-c", REPLAY_ORIGINAL_CLAIM, str(fixture), state], cwd=fixture, check=True
                )
                with closing(sqlite3.connect(path)) as current:
                    if tuple(current.iterdump()) != upgraded:
                        raise RuntimeError("historical explicit-request replay rewrote migrated original rows")
        qualification = directory / "qualification"
        qualification.mkdir()
        prior_python = install_pinned_reader(qualification, commit_id=PINNED_PREQUALIFICATION_ID)
        legacy = qualification / "untyped"
        legacy.mkdir()
        subprocess.run([str(prior_python), "-I", "-c", CREATE_LOGICAL_GENERIC, str(legacy)], cwd=legacy, check=True)
        path = legacy / "kernel.sqlite3"
        with closing(sqlite3.connect(path)) as current:
            before = tuple(current.iterdump())
        subprocess.run([str(new_python), "-I", "-c", REFUSE_LOGICAL_REUSE, str(legacy)], cwd=legacy, check=True)
        with closing(sqlite3.connect(path)) as current:
            if tuple(line for line in current.iterdump() if "ordinary_preparation_contract" not in line) != before:
                raise RuntimeError("old untyped settlement was rewritten/promoted on recovery")
        typed = qualification / "typed"
        typed.mkdir()
        subprocess.run(
            [str(new_python), "-I", "-c", CREATE_LOGICAL_GENERIC, str(typed), "logical-only"], cwd=typed, check=True
        )
        path = typed / "kernel.sqlite3"
        with closing(sqlite3.connect(path)) as current:
            before = tuple(current.iterdump())
        for reader in (old_python, prior_python):
            subprocess.run([str(reader), "-I", "-c", REFUSE_QUALIFICATION_DOWNGRADE, str(path)], cwd=typed, check=True)
        with closing(sqlite3.connect(path)) as current:
            if tuple(current.iterdump()) != before:
                raise RuntimeError("old schema5 reader changed typed settlement records")
        publication = directory / "publication"
        publication.mkdir()
        previous_python = install_pinned_reader(publication, commit_id=PINNED_PRE_PUBLICATION_ID)
        old_publication = publication / "unproven"
        old_publication.mkdir()
        subprocess.run(
            [str(previous_python), "-I", "-c", CREATE_OWNED_PUBLICATION, str(old_publication)],
            cwd=old_publication,
            check=True,
        )
        path = old_publication / "kernel.sqlite3"
        with closing(sqlite3.connect(path)) as current:
            before = tuple(current.iterdump())
        subprocess.run(
            [str(new_python), "-I", "-c", REFUSE_UNPROVEN_OWNER_AUTHORIZATION, str(old_publication)],
            cwd=old_publication,
            check=True,
        )
        with closing(sqlite3.connect(path)) as current:
            if tuple(line for line in current.iterdump() if "ordinary_preparation_contract" not in line) != before:
                raise RuntimeError("original unproven publication history was rewritten or authorized")
        new_publication = publication / "typed"
        new_publication.mkdir()
        subprocess.run(
            [str(new_python), "-I", "-c", CREATE_OWNED_PUBLICATION, str(new_publication)],
            cwd=new_publication,
            check=True,
        )
        path = new_publication / "kernel.sqlite3"
        with closing(sqlite3.connect(path)) as current:
            before = tuple(current.iterdump())
        subprocess.run(
            [str(previous_python), "-I", "-c", REFUSE_QUALIFICATION_DOWNGRADE, str(path)],
            cwd=new_publication,
            check=True,
        )
        with closing(sqlite3.connect(path)) as current:
            if tuple(current.iterdump()) != before:
                raise RuntimeError("old reader changed typed original owner authorization")
        workspace = directory / "workspace-identity"
        workspace.mkdir()
        pathname_python = install_pinned_reader(workspace, commit_id=PINNED_PRE_WORKSPACE_ID)
        for bound in (False, True):
            fixture = workspace / ("bound" if bound else "unbound")
            fixture.mkdir()
            subprocess.run(
                [
                    str(new_python if bound else pathname_python),
                    "-I",
                    "-c",
                    CREATE_LOGICAL_GENERIC,
                    str(fixture),
                    "logical-only",
                ],
                cwd=fixture,
                check=True,
            )
            path = fixture / "kernel.sqlite3"
            old = fixture / "workspaces" / "one"
            retained = old.with_name("retained")
            old.rename(retained)
            old.symlink_to(retained, target_is_directory=True)
            with closing(sqlite3.connect(path)) as current:
                before = tuple(current.iterdump())
            subprocess.run(
                [
                    str(pathname_python if bound else new_python),
                    "-I",
                    "-c",
                    REFUSE_QUALIFICATION_DOWNGRADE if bound else REFUSE_UNBOUND_WORKSPACE,
                    str(path if bound else fixture),
                ],
                cwd=fixture,
                check=True,
            )
            with closing(sqlite3.connect(path)) as current:
                after = tuple(current.iterdump())
                if (bound and after != before) or (
                    not bound and tuple(line for line in after if "ordinary_preparation_contract" not in line) != before
                ):
                    raise RuntimeError("workspace compatibility rewrote original history or identity records")
        original_owned = workspace / "original-owned-alias"
        original_owned.mkdir()
        subprocess.run(
            [str(pathname_python), "-I", "-c", CREATE_ORIGINAL_CLAIM, str(original_owned), "edited"],
            cwd=original_owned,
            check=True,
        )
        old = original_owned / "workspaces" / "one"
        retained = old.with_name("retained")
        old.rename(retained)
        old.symlink_to(retained, target_is_directory=True)
        subprocess.run(
            [str(new_python), "-I", "-c", VERIFY_ORIGINAL_OWNED_ALIAS, str(original_owned)],
            cwd=original_owned,
            check=True,
        )
        ordinary = directory / "ordinary-preparation"
        ordinary.mkdir()
        pre_ordinary_python = install_pinned_reader(ordinary, commit_id=PINNED_PRE_ORDINARY_ID)
        if prepared_ordinary is None:
            fixture = ordinary / "installed-flow"
            fixture.mkdir()
            subprocess.run(
                [str(new_python), "-I", str(ROOT / "tools/check_ordinary.py"), str(fixture), "--preparation-only"],
                cwd=fixture,
                check=True,
            )
        else:
            fixture = prepared_ordinary.resolve(strict=True)
            if not fixture.is_relative_to(storage_root.resolve(strict=True)):
                raise RuntimeError("prepared installed ordinary fixture is outside the test storage root")
        path = fixture / "pull-normal" / "state.db"
        with closing(sqlite3.connect(path)) as current:
            before = tuple(current.iterdump())
        subprocess.run(
            [str(pre_ordinary_python), "-I", "-c", REFUSE_QUALIFICATION_DOWNGRADE, str(path)], cwd=fixture, check=True
        )
        with closing(sqlite3.connect(path)) as current:
            if tuple(current.iterdump()) != before:
                raise RuntimeError("pre-ordinary reader changed controller preparation records")
        print(
            f"Installed schema upgrade: actual readers {PINNED_BASE_ID}, {PINNED_PRECLOCK_ID}, "
            f"{PINNED_PREOWNERSHIP_ID} refuse schema 8; original bytes and pre-upgrade backups preserved; "
            f"original schema-5 claims from {PINNED_INITIAL_OWNERSHIP_ID} replay unchanged "
            "and conflicting work stays fenced."
        )
        print(
            "Installed settlement qualification: untyped logical history stays unknown; "
            "old schema5 readers refuse new proof categories."
        )
        print(
            "Installed publication authorization: original owner receipts required, old unproven operations unchanged, "
            "unsafe older reader refused."
        )
        print(
            "Installed workspace identity: unbound original bytes remain unknown/unchanged; actual prior reader "
            f"{PINNED_PRE_WORKSPACE_ID} refuses the new identity category without writes; its original owned capture "
            "retains the aliased inode while the actual shared handler admits independent work without backfill."
        )
        print(f"Installed ordinary preparation: actual prior reader {PINNED_PRE_ORDINARY_ID} refuses without writes.")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit("expected installed Python, storage root and optional prepared ordinary fixture")
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) == 4 else None)
