"""Enumerate reachable states and find shortest witnesses for quest failures."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from .model import State, World


@dataclass
class Analysis:
    world: World
    states: list[State]
    edges: list[tuple[int, int, str]]
    parents: dict[int, tuple[int, str]]
    winning: set[int]
    complete: bool
    findings: list[dict[str, Any]]

    def path_to(self, index: int) -> list[str]:
        path = []
        while index in self.parents:
            index, action = self.parents[index]
            path.append(action)
        return list(reversed(path))

    @property
    def reachable_quests(self) -> set[str]:
        return {action for _, _, action in self.edges}

    def to_dict(self, *, graph: bool = True) -> dict[str, Any]:
        goals = [i for i, state in enumerate(self.states) if self.world.is_goal(state)]
        result = {
            "schema_version": "1.0", "title": self.world.title,
            "status": "inconclusive" if not self.complete else ("issues" if self.findings else "passed"),
            "scope": "finite-model; once-only quests; conjunctive conditions; bounded inventory",
            "search_complete": self.complete, "states_explored": len(self.states),
            "transitions": len(self.edges), "goal_reachable": bool(goals),
            "goal_witness": self.path_to(goals[0]) if goals else None,
            "reachable_quests": sorted(self.reachable_quests), "findings": self.findings,
        }
        if graph:
            result["graph"] = {
                "nodes": [{"id": i, **self.world.describe(state),
                           "goal": self.world.is_goal(state),
                           "can_reach_goal": i in self.winning if self.complete else None}
                          for i, state in enumerate(self.states)],
                "edges": [{"source": a, "target": b, "quest": q} for a, b, q in self.edges],
            }
        return result


def analyze(world: World, *, max_states: int = 50_000) -> Analysis:
    if type(max_states) is not int or max_states < 1:
        raise ValueError("max_states must be a positive integer")
    states = [world.initial]
    indexes = {world.initial: 0}
    parents: dict[int, tuple[int, str]] = {}
    edges: list[tuple[int, int, str]] = []
    queue = deque([0])
    complete = True
    while queue and complete:
        source = queue.popleft()
        # Declared goals are terminal: post-ending optional actions are outside scope.
        if world.is_goal(states[source]):
            continue
        for quest in world.quests:
            target_state = world.step(states[source], quest)
            if target_state is None:
                continue
            if target_state not in indexes:
                if len(states) >= max_states:
                    complete = False
                    break
                target = len(states)
                indexes[target_state] = target
                states.append(target_state)
                parents[target] = (source, quest.id)
                queue.append(target)
            edges.append((source, indexes[target_state], quest.id))
    winning = {i for i, state in enumerate(states) if world.is_goal(state)}
    predecessors: dict[int, list[int]] = {}
    for source, target, _ in edges:
        predecessors.setdefault(target, []).append(source)
    queue = deque(sorted(winning))
    while queue:
        for predecessor in predecessors.get(queue.popleft(), []):
            if predecessor not in winning:
                winning.add(predecessor)
                queue.append(predecessor)
    result = Analysis(world, states, edges, parents, winning, complete, [])
    if not complete:
        result.findings.append({"code": "SEARCH_LIMIT_REACHED", "severity": "warning",
                                "message": f"Stopped at {max_states} states; no unreachability or softlock claims are made.",
                                "quests": [], "witness": []})
        return result
    reachable = result.reachable_quests
    for quest in world.quests:
        if quest.id not in reachable:
            result.findings.append({"code": "UNREACHABLE_QUEST", "severity": "warning",
                                    "message": f"Quest {quest.id!r} cannot complete before the declared ending.",
                                    "quests": [quest.id], "witness": []})
    if 0 not in winning:
        result.findings.append({"code": "GOAL_UNREACHABLE", "severity": "error",
                                "message": "No legal sequence reaches all declared goals.",
                                "quests": list(world.goals), "witness": [],
                                "initial_blockers": {q.id: world.blocked_by(world.initial, q)
                                                     for q in world.quests}})
    else:
        # Report one shortest witness per action that crosses into a losing region.
        # A losing state need not be a dead end: some side quests may still work.
        entries: dict[str, tuple[int, int]] = {}
        for source, target, action in edges:
            if source in winning and target not in winning:
                entries.setdefault(action, (source, target))
        for action, (source, target) in entries.items():
            result.findings.append({
                "code": "SOFTLOCK", "severity": "error", "quests": [action],
                "message": f"Completing {action!r} can make the declared goals unreachable.",
                "witness": result.path_to(source) + [action],
                "state": world.describe(states[target]),
                "blocked_quests": {q.id: world.blocked_by(states[target], q)
                                   for q in world.quests if q.id not in states[target].completed},
            })
    return result
