# SPDX-License-Identifier: Apache-2.0
"""Versioned descriptor bytes; payloads remain in externally managed custody."""

import re
from dataclasses import dataclass
from typing import cast

from creatidy_kernel.core.intake import digest, encode, object_from

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
SHA256 = re.compile(r"[a-f0-9]{64}")
MAX_OUTPUTS = 32
MAX_OBJECT_BYTES = 64 * 1024 * 1024
MAX_DESCRIPTOR_BYTES = 16 * 1024
EXTERNAL_REFERENCE = "external-artifact:v1:"


@dataclass(frozen=True, slots=True)
class ExternalArtifact:
    custody: str
    sha256: str
    size: int

    def __post_init__(self) -> None:
        if (
            type(self.custody) is not str
            or not TOKEN.fullmatch(self.custody)
            or type(self.sha256) is not str
            or not SHA256.fullmatch(self.sha256)
            or type(self.size) is not int
            or not 0 <= self.size <= MAX_OBJECT_BYTES
        ):
            raise ValueError("bounded exact external content address required")

    @property
    def locator(self) -> str:
        return f"sha256/{self.sha256}"

    @property
    def payload(self) -> dict[str, object]:
        return {
            "version": 1,
            "custody": self.custody,
            "locator": self.locator,
            "revision": f"sha256:{self.sha256}",
            "sha256": self.sha256,
            "size": self.size,
        }

    @classmethod
    def parse(cls, value: object) -> "ExternalArtifact":
        raw = object_from(encode(value))
        try:
            result = cls(cast(str, raw["custody"]), cast(str, raw["sha256"]), cast(int, raw["size"]))
        except (KeyError, TypeError) as error:
            raise ValueError("invalid external artifact descriptor") from error
        if encode(result.payload) != encode(value):
            raise ValueError("unsupported external artifact descriptor")
        return result


def parse_submission(data: bytes) -> tuple[str, dict[str, ExternalArtifact]]:
    if len(data) > MAX_DESCRIPTOR_BYTES:
        raise ValueError("external descriptor submission exceeds the byte bound")
    value = object_from(data)
    attempt, outputs = value.get("attempt"), value.get("outputs")
    if (
        set(value) != {"version", "attempt", "outputs"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or type(attempt) is not str
        or not SHA256.fullmatch(attempt)
        or type(outputs) is not dict
        or not 0 < len(cast(dict[str, object], outputs)) <= MAX_OUTPUTS
        or any(not TOKEN.fullmatch(name) for name in cast(dict[str, object], outputs))
    ):
        raise ValueError("external descriptor submission must bind exact Attempt and named outputs")
    result = {name: ExternalArtifact.parse(item) for name, item in cast(dict[str, object], outputs).items()}
    if encode({"version": 1, "attempt": attempt, "outputs": {k: v.payload for k, v in result.items()}}) != data:
        raise ValueError("noncanonical external descriptor submission")
    return attempt, result


@dataclass(frozen=True, slots=True)
class CustodyReceipt:
    descriptor: ExternalArtifact
    binding: str
    identity: tuple[int, ...]

    @property
    def payload(self) -> dict[str, object]:
        return {
            "version": 1,
            "descriptor": self.descriptor.payload,
            "binding": self.binding,
            "identity": list(self.identity),
        }

    @property
    def digest(self) -> str:
        return digest(encode(self.payload))
