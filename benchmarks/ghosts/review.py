"""Recompute the Ghosts decision from measurements, ignoring cached verdicts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from . import assess, settlement_orders, validate_fixtures
from .replay import (
    CONTENT_SHA, ENGINE_SHA, MIGRATION_SHA, PILOT, RELEASE_SHA, SEED, STATE_KEYS,
    initial_save, read_observations,
)


POLICIES = ("preserve_finished", "backfill_entry")
VARIANTS = ("prevention_only", "upstream", "active_only", "upstream_guard", "active_only_guard")
SAMPLE = Path(__file__).with_name("sample.json")


def _check(condition: bool, label: str) -> None:
    if not condition:
        raise ValueError(f"Missing or inconsistent evidence: {label}")


def _trace(folder: Path, digest: str, expected: dict[str, int]) -> None:
    _check(sha256((folder / "input.txt").read_bytes()).hexdigest() == digest, str(folder))
    _check(not (folder / "stderr.txt").stat().st_size, str(folder))
    output = (folder / "stdout.txt").read_text(encoding="utf-8")
    _check(read_observations(output, list(expected)) == expected, str(folder))


def _states(states: list[dict]) -> dict[str, int]:
    return {f"s{i}_{key}": state[key] for i, state in enumerate(states) for key in STATE_KEYS}


def _dialogue(observed: bool) -> dict[str, int]:
    return {"offered": int(observed), "effect": int(observed)}


def review(report: dict, traces: Path | None = None) -> dict[str, dict[str, bool]]:
    """Validate paired observations. Optionally check the original run directory."""
    identity = {
        "case": "endless-sky/ghosts-14-15", "seed": SEED,
        "release_sha256": RELEASE_SHA, "engine_sha256": ENGINE_SHA,
        "content_sha256_lf": CONTENT_SHA, "migration_source_sha256_lf": MIGRATION_SHA,
        "model_inference_used": False,
    }
    _check(all(report[k] == v for k, v in identity.items()), "experiment identity")
    fixtures, variants = report["fixtures"], report["variants"]
    orders = settlement_orders()
    orders["marked"] = orders["stuck"]
    _check(set(fixtures) == set(orders) and set(variants) == set(VARIANTS), "experiment grid")
    validate_fixtures(fixtures)
    for key, order in orders.items():
        fixture = fixtures[key]
        _check(fixture["order"] == order and fixture["entered_at_start"] is True
               and fixture["clear_on_complete"] is (key != "marked"), key)
        _check(bool(re.fullmatch("[a-f0-9]{64}", fixture["sha256"])), key)
        if traces is not None:
            folder = traces / "setup" / key
            seed = initial_save(order, prevent=key == "marked")
            _trace(folder, sha256(seed).hexdigest(), _states([fixture["state"]]))
            saved = (folder / "saves" / PILOT).read_bytes()
            _check(sha256(saved).hexdigest() == fixture["sha256"], key)
    _check(len({v["sha256"] for v in fixtures.values()}) == len(fixtures), "distinct saves")

    results = {}
    for name in VARIANTS:
        rows = variants[name]["rows"]
        present = variants[name]["companion_dialogue"]
        _check(set(rows) == set(fixtures) and type(present) is bool, name)
        if traces is not None:
            seed = sha256(initial_save(["q14"])).hexdigest()
            _trace(traces / name / "companion_present", seed, _dialogue(present))
        for key, fixture in fixtures.items():
            row = rows[key]
            label = f"{name}/{key}"
            digest = fixture["sha256"]
            states = row["states"]
            _check(row["input_sha256"] == digest and len(states) == 3
                   and states[0] == fixture["state"], label)
            _check(type(row["first_dialogue"]) is bool and type(row["final_dialogue"]) is bool, label)
            for state in states:
                _check(set(state) == set(STATE_KEYS)
                       and all(type(v) is int and v in (0, 1) for v in state.values())
                       and state["active14"] + state["done14"] == 1, label)
            if traces is not None:
                folder = traces / name / key
                _trace(folder / "settlement", digest, _states(states))
                _trace(folder / "first_departure", digest, _dialogue(row["first_dialogue"]))
                final = (folder / "settlement" / "saves" / PILOT).read_bytes()
                _trace(folder / "after_two_landings", sha256(final).hexdigest(),
                       _dialogue(row["final_dialogue"]))
        results[name] = assess(rows, present)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=SAMPLE)
    parser.add_argument("--policy", choices=POLICIES, required=True)
    parser.add_argument("--timing", choices=("immediate", "eventual"), default="immediate")
    parser.add_argument("--check-traces", action="store_true", help="Also check files beside the report")
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        results = review(report, args.report.parent if args.check_traces else None)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        print(f"Review incomplete: {exc}", file=sys.stderr)
        return 2
    required = [args.policy]
    if args.timing == "immediate":
        required.append("quiet_first_departure")
    accepted = []
    for name, verdict in results.items():
        failures = [key for key in required if not verdict[key]]
        if not failures:
            accepted.append(name)
        print(f"{name:18} " + ("FAIL " + ", ".join(failures) if failures else "PASS"))
    print("Accepted: " + (", ".join(accepted) or "none"))
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
