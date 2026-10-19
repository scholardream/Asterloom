"""Strict parsing and executable semantics for the finite quest model.

One action completes one quest once. Inventory is bounded, flags are boolean,
and every precondition is conjunctive. These restrictions make exhaustive
state exploration possible; this is not a simulation of an arbitrary engine.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any


class ModelError(ValueError):
    """A document does not satisfy Asterloom's supported model."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ModelError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def load_json(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise ModelError(f"Invalid JSON at line {exc.lineno}: {exc.msg}") from exc


def _object(value: Any, path: str, allowed: set[str], required: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict):
        raise ModelError(f"{path}: expected an object")
    if missing := required - value.keys():
        raise ModelError(f"{path}: missing fields {sorted(missing)}")
    if unknown := value.keys() - allowed:
        raise ModelError(f"{path}: unsupported fields {sorted(unknown)}")
    return value


def _identifier(value: Any, path: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_\-]*", value):
        raise ModelError(f"{path}: expected an identifier such as 'silver_key'")
    return value


def _integer(value: Any, path: str, minimum: int | None = None) -> int:
    if type(value) is not int or (minimum is not None and value < minimum):
        raise ModelError(f"{path}: expected an integer" +
                         (f" >= {minimum}" if minimum is not None else ""))
    return value


def _id_list(value: Any, path: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ModelError(f"{path}: expected an array")
    result = tuple(_identifier(item, path) for item in value)
    if len(result) != len(set(result)):
        raise ModelError(f"{path}: duplicate identifiers")
    return result


def _mapping(value: Any, path: str, known: tuple[str, ...], *, boolean: bool,
             nonnegative: bool = False) -> tuple[tuple[int, Any], ...]:
    if not isinstance(value, dict):
        raise ModelError(f"{path}: expected an object")
    result = []
    for name, entry in value.items():
        if name not in known:
            raise ModelError(f"{path}: unknown identifier {name!r}")
        if boolean:
            if type(entry) is not bool:
                raise ModelError(f"{path}/{name}: expected a boolean")
        else:
            _integer(entry, f"{path}/{name}", 0 if nonnegative else None)
        result.append((known.index(name), entry))
    return tuple(result)


@dataclass(frozen=True)
class State:
    completed: frozenset[str]
    flags: tuple[bool, ...]
    items: tuple[int, ...]


@dataclass(frozen=True)
class Quest:
    id: str
    title: str
    completed: tuple[str, ...]
    required_flags: tuple[tuple[int, bool], ...]
    required_items: tuple[tuple[int, int], ...]
    flag_effects: tuple[tuple[int, bool], ...]
    item_effects: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class World:
    title: str
    flags: tuple[str, ...]
    items: tuple[str, ...]
    capacities: tuple[int, ...]
    quests: tuple[Quest, ...]
    goals: tuple[str, ...]
    initial: State

    def is_goal(self, state: State) -> bool:
        return all(goal in state.completed for goal in self.goals)

    def blocked_by(self, state: State, quest: Quest) -> list[str]:
        reasons = []
        if quest.id in state.completed:
            reasons.append("already completed")
        for required in quest.completed:
            if required not in state.completed:
                reasons.append(f"quest {required!r} is incomplete")
        for index, expected in quest.required_flags:
            if state.flags[index] != expected:
                reasons.append(f"flag {self.flags[index]!r} must be {expected}")
        for index, minimum in quest.required_items:
            if state.items[index] < minimum:
                reasons.append(f"item {self.items[index]!r} needs {minimum}, has {state.items[index]}")
        for index, delta in quest.item_effects:
            quantity = state.items[index] + delta
            if not 0 <= quantity <= self.capacities[index]:
                reasons.append(f"item {self.items[index]!r} would leave [0, {self.capacities[index]}]")
        return reasons

    def step(self, state: State, quest: Quest) -> State | None:
        if self.blocked_by(state, quest):
            return None
        flags, items = list(state.flags), list(state.items)
        for index, value in quest.flag_effects:
            flags[index] = value
        for index, delta in quest.item_effects:
            items[index] += delta
        return State(state.completed | {quest.id}, tuple(flags), tuple(items))

    def describe(self, state: State) -> dict[str, Any]:
        return {"completed": sorted(state.completed),
                "flags": dict(zip(self.flags, state.flags)),
                "items": dict(zip(self.items, state.items))}


def parse_world(document: Any) -> World:
    root = _object(document, "$", {"schema_version", "title", "flags", "items", "quests", "goals"},
                   {"schema_version", "title", "quests", "goals"})
    if root["schema_version"] != "1.0":
        raise ModelError("schema_version: only '1.0' is supported")
    if not isinstance(root["title"], str) or not root["title"].strip():
        raise ModelError("title: expected non-empty text")
    flag_data = root.get("flags", {})
    if not isinstance(flag_data, dict):
        raise ModelError("flags: expected an object of initial boolean values")
    for name, value in flag_data.items():
        _identifier(name, "flags")
        if type(value) is not bool:
            raise ModelError(f"flags/{name}: expected a boolean")
    item_data = root.get("items", {})
    if not isinstance(item_data, dict):
        raise ModelError("items: expected an object")
    for name, spec in item_data.items():
        _identifier(name, "items")
        _object(spec, f"items/{name}", {"initial", "max"}, {"initial", "max"})
        initial = _integer(spec["initial"], f"items/{name}/initial", 0)
        maximum = _integer(spec["max"], f"items/{name}/max", 1)
        if initial > maximum:
            raise ModelError(f"items/{name}: initial exceeds max")
    flags, items = tuple(sorted(flag_data)), tuple(sorted(item_data))
    raw_quests = root["quests"]
    if not isinstance(raw_quests, list) or not raw_quests:
        raise ModelError("quests: expected a non-empty array")
    quests = []
    for index, raw in enumerate(raw_quests):
        path = f"quests/{index}"
        q = _object(raw, path, {"id", "title", "requires", "effects"}, {"id"})
        quest_id = _identifier(q["id"], path + "/id")
        title = q.get("title", quest_id)
        if not isinstance(title, str) or not title.strip():
            raise ModelError(f"{path}/title: expected non-empty text")
        req = _object(q.get("requires", {}), path + "/requires", {"completed", "flags", "items"})
        eff = _object(q.get("effects", {}), path + "/effects", {"flags", "items"})
        quests.append(Quest(
            quest_id, title, _id_list(req.get("completed", []), path + "/requires/completed"),
            _mapping(req.get("flags", {}), path + "/requires/flags", flags, boolean=True),
            _mapping(req.get("items", {}), path + "/requires/items", items, boolean=False, nonnegative=True),
            _mapping(eff.get("flags", {}), path + "/effects/flags", flags, boolean=True),
            _mapping(eff.get("items", {}), path + "/effects/items", items, boolean=False),
        ))
    quest_ids = [quest.id for quest in quests]
    if len(quest_ids) != len(set(quest_ids)):
        raise ModelError("quests: duplicate quest IDs")
    for quest in quests:
        for required in quest.completed:
            if required not in quest_ids:
                raise ModelError(f"quest {quest.id!r}: unknown prerequisite {required!r}")
    goals = _id_list(root["goals"], "goals")
    if not goals or any(goal not in quest_ids for goal in goals):
        raise ModelError("goals: expected at least one existing quest ID")
    return World(root["title"], flags, items,
                 tuple(item_data[name]["max"] for name in items), tuple(quests), goals,
                 State(frozenset(), tuple(flag_data[name] for name in flags),
                       tuple(item_data[name]["initial"] for name in items)))
