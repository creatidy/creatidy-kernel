# SPDX-License-Identifier: Apache-2.0
"""Received ordinary Program inputs, not another workflow state machine."""

from dataclasses import dataclass
from typing import cast

from creatidy_kernel.core.drivers import DriverSubject
from creatidy_kernel.core.external_artifacts import MAX_OUTPUTS, TOKEN
from creatidy_kernel.core.intake import Draft, IssueSubject, digest, encode, object_from
from creatidy_kernel.core.ordinary_qualified import QualifiedDependencyCut, QualifiedDraft


@dataclass(frozen=True, slots=True)
class DependencyEvidence:
    subject: IssueSubject
    required: tuple[tuple[str, str, int], ...]
    reference: str
    observed_at: int
    fresh_until: int
    complete: bool

    def __post_init__(self) -> None:
        if (
            type(self.subject) is not IssueSubject
            or type(self.required) is not tuple
            or any(
                type(item) is not tuple
                or len(item) != 3
                or type(item[0]) is not str
                or type(item[1]) is not str
                or type(item[2]) is not int
                or item[2] <= 0
                for item in self.required
            )
            or len(set(self.required)) != len(self.required)
            or type(self.reference) is not str
            or not self.reference
            or type(self.observed_at) is not int
            or type(self.fresh_until) is not int
            or self.fresh_until < self.observed_at
            or type(self.complete) is not bool
        ):
            raise ValueError("immutable native dependency evidence required")

    @property
    def meaning(self) -> dict[str, object]:
        return {
            "subject": self.subject.payload(),
            "required": self.required,
            "reference": self.reference,
            "complete": self.complete,
        }

    @property
    def payload(self) -> dict[str, object]:
        return {**self.meaning, "observed_at": self.observed_at, "fresh_until": self.fresh_until}


@dataclass(frozen=True, slots=True)
class ArtifactStage:
    unit: str
    method: str
    predecessors: tuple[str, ...]
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    owner_acceptance: bool

    def __post_init__(self) -> None:
        if (
            type(self.unit) is not str
            or not TOKEN.fullmatch(self.unit)
            or type(self.method) is not str
            or not self.method.strip()
            or len(self.method) > 4096
            or type(self.owner_acceptance) is not bool
            or not self.outputs
            or any(
                type(values) is not tuple
                or len(values) > MAX_OUTPUTS
                or any(type(item) is not str or not TOKEN.fullmatch(item) for item in values)
                or tuple(sorted(set(values))) != values
                for values in (self.predecessors, self.inputs, self.outputs)
            )
        ):
            raise ValueError("bounded canonical external stage declarations required")

    @property
    def payload(self) -> dict[str, object]:
        return {
            "unit": self.unit,
            "method": self.method,
            "predecessors": self.predecessors,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "owner_acceptance": self.owner_acceptance,
        }


@dataclass(frozen=True, slots=True)
class ArtifactPlan:
    stages: tuple[ArtifactStage, ...]
    sources: tuple[tuple[str, DriverSubject], ...]

    def __post_init__(self) -> None:
        if (
            type(self.stages) is not tuple
            or not 0 < len(self.stages) <= MAX_OUTPUTS
            or any(type(stage) is not ArtifactStage for stage in self.stages)
            or len({stage.unit for stage in self.stages}) != len(self.stages)
            or type(self.sources) is not tuple
            or len(self.sources) > MAX_OUTPUTS
            or any(type(item) is not tuple or len(item) != 2 for item in self.sources)
            or any(
                type(name) is not str
                or not TOKEN.fullmatch(name)
                or type(subject) is not DriverSubject
                or subject.binding.family != "knowledge"
                or subject.revision is None
                for name, subject in self.sources
            )
            or len(dict(self.sources)) != len(self.sources)
        ):
            raise ValueError("finite tracker-free plan and exact knowledge subjects required")

    @property
    def payload(self) -> dict[str, object]:
        return {
            "stages": [stage.payload for stage in self.stages],
            "sources": [[name, subject.reference] for name, subject in self.sources],
        }

    @classmethod
    def parse(cls, value: object) -> "ArtifactPlan":
        raw = object_from(encode(value))
        stages = tuple(
            ArtifactStage(
                cast(str, item["unit"]),
                cast(str, item["method"]),
                tuple(cast(list[str], item["predecessors"])),
                tuple(cast(list[str], item["inputs"])),
                tuple(cast(list[str], item["outputs"])),
                cast(bool, item["owner_acceptance"]),
            )
            for item in cast(list[dict[str, object]], raw["stages"])
        )
        plan = cls(
            stages, tuple((name, DriverSubject.parse(ref)) for name, ref in cast(list[list[str]], raw["sources"]))
        )
        if encode(plan.payload) != encode(value):
            raise ValueError("noncanonical artifact plan")
        return plan


@dataclass(frozen=True, slots=True)
class OrdinaryProposal:
    program_id: str
    objective: str
    drafts: tuple[Draft, ...]
    dependencies: tuple[DependencyEvidence, ...]
    qualified_cuts: tuple[QualifiedDependencyCut, ...] = ()
    qualified_drafts: tuple[QualifiedDraft, ...] = ()
    artifact_plan: ArtifactPlan | None = None

    def __post_init__(self) -> None:
        if (
            type(self.program_id) is not str
            or not self.program_id.strip()
            or type(self.objective) is not str
            or not self.objective.strip()
            or type(self.drafts) is not tuple
            or not (self.drafts or self.qualified_drafts or self.artifact_plan)
            or (
                self.artifact_plan is not None
                and (
                    type(self.artifact_plan) is not ArtifactPlan
                    or bool(self.drafts or self.qualified_drafts or self.qualified_cuts or self.dependencies)
                )
            )
            or any(type(item) is not Draft for item in self.drafts)
            or type(self.dependencies) is not tuple
            or any(type(item) is not DependencyEvidence for item in self.dependencies)
            or len(self.dependencies) != len(self.drafts)
            or len({item.task_id for item in self.drafts}) != len(self.drafts)
            or tuple(item.evidence.subject for item in self.drafts) != tuple(item.subject for item in self.dependencies)
            or type(self.qualified_cuts) is not tuple
            or any(type(item) is not QualifiedDependencyCut for item in self.qualified_cuts)
            or len({(item.subject.binding, item.subject.kind, item.subject.key) for item in self.qualified_cuts})
            != len(self.qualified_cuts)
            or type(self.qualified_drafts) is not tuple
            or any(type(item) is not QualifiedDraft for item in self.qualified_drafts)
            or len({item.task_id for item in (*self.drafts, *self.qualified_drafts)})
            != len(self.drafts) + len(self.qualified_drafts)
            or len(
                {
                    (item.cut.subject.binding, item.cut.subject.kind, item.cut.subject.key)
                    for item in self.qualified_drafts
                }
            )
            != len(self.qualified_drafts)
        ):
            raise ValueError("finite ordinary proposal and received dependency subjects required")

    @property
    def payload(self) -> dict[str, object]:
        value: dict[str, object] = {
            "version": 4 if self.artifact_plan else 3 if self.qualified_drafts else 2 if self.qualified_cuts else 1,
            "kind": "ordinary-program-proposal",
            "program": self.program_id,
            "objective": self.objective,
            "drafts": [item.payload() for item in self.drafts],
            "dependencies": [item.payload for item in self.dependencies],
        }
        if self.qualified_cuts:
            value["qualified_cuts"] = [item.payload for item in self.qualified_cuts]
        if self.qualified_drafts:
            value["qualified_cuts"] = [item.payload for item in self.qualified_cuts]
            value["qualified_drafts"] = [item.payload() for item in self.qualified_drafts]
        if self.artifact_plan is not None:
            value["artifact_plan"] = self.artifact_plan.payload
        return value

    @property
    def digest(self) -> str:
        return digest(encode(self.payload))
