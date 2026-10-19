"""Constrained patch evaluation. Model output is always an untrusted proposal."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any

from .explorer import Analysis, analyze
from .model import ModelError, parse_world


class PatchError(ValueError):
    """A proposed patch is stale, out of scope, or not an improvement."""


def fingerprint(document: dict) -> str:
    payload = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _resolve(document: dict, path: str) -> tuple[dict, str]:
    # The narrow path grammar deliberately excludes arbitrary file/array edits.
    if not re.fullmatch(r"/quests/(0|[1-9][0-9]*)/(requires|effects)/(items|flags)/[a-zA-Z][a-zA-Z0-9_\-]*", path):
        raise PatchError(f"Unsupported patch path: {path!r}; only existing quest item/flag conditions or effects may change")
    _, _, index, section, kind, key = path.split("/")
    try:
        parent = document["quests"][int(index)][section][kind]
        parent[key]
    except (IndexError, KeyError, TypeError) as exc:
        raise PatchError(f"Patch target does not exist: {path}") from exc
    return parent, key


def validate_operations(document: dict, operations: Any, allowed_paths: list[str]) -> list[dict]:
    if not allowed_paths:
        raise PatchError("At least one explicit --allow-path is required")
    for path in allowed_paths:
        _resolve(document, path)
    if not isinstance(operations, list) or not 1 <= len(operations) <= 8:
        raise PatchError("Expected between 1 and 8 replace operations")
    seen = set()
    for operation in operations:
        if not isinstance(operation, dict) or set(operation) != {"op", "path", "value"}:
            raise PatchError("Each operation must contain exactly op, path, and value")
        path = operation["path"]
        if operation["op"] != "replace" or not isinstance(path, str):
            raise PatchError("Only replace operations with a string path are supported")
        if path not in allowed_paths:
            raise PatchError(f"Patch is outside the allowed scope: {path}")
        if path in seen:
            raise PatchError(f"Duplicate patch target: {path}")
        seen.add(path)
        parent, key = _resolve(document, path)
        if type(operation["value"]) is not type(parent[key]):
            raise PatchError(f"Patch must preserve the value type at {path}")
        if operation["value"] == parent[key]:
            raise PatchError(f"Patch has no effect at {path}")
    return operations


def make_proposal(document: dict, operations: list[dict], *, rationale: str = "") -> dict:
    return {"schema_version": "1.0", "base_sha256": fingerprint(document),
            "rationale": rationale, "patch": operations}


@dataclass
class Repair:
    document: dict
    before: Analysis
    after: Analysis
    proposal: dict

    def to_dict(self) -> dict:
        return {"accepted": True, "base_sha256": self.proposal["base_sha256"],
                "patched_sha256": fingerprint(self.document), "patch": self.proposal["patch"],
                "before": self.before.to_dict(graph=False), "after": self.after.to_dict(graph=False),
                "scope": "Validated in the supplied finite model; authorial intent requires review."}


def verify_patch(document: dict, proposal: Any, *, allowed_paths: list[str],
                 max_states: int = 50_000) -> Repair:
    if not isinstance(proposal, dict) or set(proposal) - {"schema_version", "base_sha256", "rationale", "patch"}:
        raise PatchError("Expected a proposal object with schema_version, base_sha256, rationale, and patch")
    if proposal.get("schema_version") != "1.0":
        raise PatchError("Proposal schema_version must be '1.0'")
    if proposal.get("base_sha256") != fingerprint(document):
        raise PatchError("Stale proposal: base_sha256 does not match the current document")
    if not isinstance(proposal.get("rationale", ""), str):
        raise PatchError("Proposal rationale must be text")
    before = analyze(parse_world(document), max_states=max_states)
    if not before.complete:
        raise PatchError("Baseline search is incomplete; refusing to accept a repair")
    operations = validate_operations(document, proposal.get("patch"), allowed_paths)
    candidate = deepcopy(document)
    for operation in operations:
        parent, key = _resolve(candidate, operation["path"])
        parent[key] = operation["value"]
    try:
        after = analyze(parse_world(candidate), max_states=max_states)
    except ModelError as exc:
        raise PatchError(f"Patched document is invalid: {exc}") from exc
    if not after.complete:
        raise PatchError("Patched search is incomplete; refusing to accept a repair")
    if 0 not in after.winning:
        raise PatchError("Patched document still has no path to the declared goals")
    if not before.reachable_quests <= after.reachable_quests:
        lost = sorted(before.reachable_quests - after.reachable_quests)
        raise PatchError(f"Patch makes previously reachable quests unreachable: {lost}")
    def signatures(analysis: Analysis) -> set[tuple[str, tuple[str, ...]]]:
        return {(finding["code"], tuple(finding["quests"])) for finding in analysis.findings}
    old, new = signatures(before), signatures(after)
    if new - old:
        raise PatchError("Patch introduces new findings")
    if not new < old:
        raise PatchError("Patch does not remove any finding")
    return Repair(candidate, before, after, proposal)
