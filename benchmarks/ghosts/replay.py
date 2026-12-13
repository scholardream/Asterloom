"""Replay a reduced Ghosts regression with the official Windows 0.11.3 engine."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

from . import assess, settlement_orders, validate_fixtures


RELEASE_SHA = "f5d5b7dde37a486b0cbf873e0ece502c0747b660ee133e31c1e4f73559a815ef"
ENGINE_SHA = "1fe4d54bdda91501f2c604a0b62a1cf6832155ba91cb9cb32823c170d1decebd"
CONTENT_SHA = "709be82e506bb7f16ab58c20c19daa81824e76d3356bcdec4130ef00cdb843db"
MIGRATION_SHA = "7914228b7c677a816c824127b0b8d6a33afc25f7e747eee4cf6ca88d43939366"
MISSION_FILE = Path("data/successors/successor 2 ghosts.txt")
FLAG = "successors: ghosts entered kasii-sola"
PATCH = "Successors: Ghosts 14 to 15 Patch"
REMARKS = "Successors: Saajret Remarks"
STATE_KEYS = {
    "active14": "Successors: Ghosts 14: active",
    "done14": "Successors: Ghosts 14: done",
    "entered": FLAG,
    "migration": f"{PATCH}: offered",
}
SEED = 42
TEST = "Asterloom Ghosts"
PILOT = "Case Tester.txt"
LOAD = '\t\tinput\n\t\t\tkey l\n' * 2
# Give takeoff time to finish and dismiss incidental prompts before navigating.
DEPART = '\t\tinput\n\t\t\tkey d\n' + '\t\tinput\n\t\t\tkey Return\n' * 3
DEPART += '\t\tassert\n\t\t\t"flagship landed" == 0\n'
LAND = '''		navigate
			"travel destination" Earth
		input
			command land
		apply
			"asterloom wait" = 0
		label "wait{index}"
		apply
			"asterloom wait" ++
		assert
			"asterloom wait" < 1200
		branch "wait{index}"
			"flagship landed" == 0
		input
			key Return
		input
			key Return
'''


def checked_text(path: Path, digest: str) -> str:
    text = path.read_text(encoding="utf-8")
    if sha256(text.encode()).hexdigest() != digest:
        raise ValueError(f"Unexpected content at {path}. Check the pinned revision.")
    return text


def migrations(source: str) -> dict[str, str]:
    """Use only the upstream landing mission, plus one experimental guard."""
    start = source.index(f'mission "{PATCH}"\n')
    block = source[start:source.index("\n\n", start)] + "\n"
    guard = '\t\thas "Successors: Ghosts 14: active"\n'
    guarded = block.replace("\tto offer\n", "\tto offer\n" + guard, 1)
    if block == guarded:
        raise ValueError("Missing offer condition in upstream mission")
    return {"prevention_only": "", "upstream": block, "active_only": guarded}


def guard_remarks(source: str) -> str:
    """Keep the original encounter but exclude pilots who completed Ghosts 15."""
    start = source.index(f'mission "{REMARKS}"\n')
    end = source.index("\n\n", start)
    block = source[start:end]
    condition = '\t\tnot "Successors: Ghosts 15: done"\n'
    if block.count("\tto offer\n") != 1:
        raise ValueError("Expected one dialogue offer condition")
    guarded = block.replace("\tto offer\n", "\tto offer\n" + condition)
    return source[:start] + guarded + source[end:]


def initial_save(order: list[str], *, prevent: bool = False) -> bytes:
    """Snapshot both missions at the same destination, with all waypoints met."""
    pilot = Path(__file__).with_name("pilot.txt").read_text(encoding="utf-8")
    missions = {
        "q14": 'mission "Successors: Ghosts 14"\n\tname Test14\n\tdestination Earth\n'
               f'\tto complete\n\t\thas "{FLAG}"\n',
        "q15": 'mission "Successors: Ghosts 15"\n\tname Test15\n\tdestination Earth\n',
    }
    if not prevent:
        missions["q15"] += f'\ton complete\n\t\tclear "{FLAG}"\n'
    conditions = [
        f"Successors: Ghosts {quest[1:]}: {state}"
        for quest in sorted(order)
        for state in ("offered", "active")
    ]
    # The positive dialogue control starts before the companion leaves.
    if "q15" in order:
        conditions.append(FLAG)
    body = pilot.rstrip() + "\n" + "".join(missions[q] for q in order)
    return (body + "conditions\n" + "".join(f'\t"{key}"\n' for key in conditions)).encode()


def observe(label: str, key: str) -> str:
    """Have the engine report a binary condition, independently of expectations."""
    return f'''		assert
			or
				"{key}" == 0
				"{key}" == 1
		branch "{label}_zero"
			"{key}" == 0
		debug "OBS {label} 1"
		branch "{label}_end"
			"{key}" == 1
		label "{label}_zero"
		debug "OBS {label} 0"
		label "{label}_end"
'''


def checkpoint(index: int) -> str:
    checks = '''		assert
			"flagship landed" == 1
			"flagship planet: Earth" == 1
			"Successors: Ghosts 15: done" == 1
			"Successors: Ghosts 15: active" == 0
'''
    return checks + "".join(observe(f"s{index}_{name}", key) for name, key in STATE_KEYS.items())


def read_observations(output: str, labels: list[str]) -> dict[str, int]:
    observations = {}
    lines = [line for line in output.splitlines() if line.startswith("OBS ")]
    if len(lines) != len(labels) or output.splitlines()[-1:] != ["ASTERLOOM_END"]:
        raise ValueError("Incomplete engine trace")
    if output.splitlines().count("ASTERLOOM_END") != 1:
        raise ValueError("Multiple engine traces")
    for line, label in zip(lines, labels):
        if line not in (f"OBS {label} 0", f"OBS {label} 1"):
            raise ValueError(f"Invalid engine observation for {label}: {line}")
        observations[label] = int(line[-1])
    return observations


def execute(engine: Path, folder: Path, save: bytes, plugin: str, steps: str,
            labels: list[str]) -> dict[str, int]:
    """Run a single isolated profile. Keep every input and diagnostic on failure."""
    data = folder / "plugins" / "asterloom" / "data"
    data.mkdir(parents=True)
    saves = folder / "saves"
    saves.mkdir()
    (saves / PILOT).write_bytes(save)
    (folder / "input.txt").write_bytes(save)
    (folder / "preferences.txt").write_text(
        '"help: basics 1" 1\n"help: basics 2" 1\n"help: basics 3" 1\n"help: navigation" 1\n',
        encoding="utf-8",
    )
    script = plugin + f'\ntest "{TEST}"\n\tstatus active\n\tsequence\n' + LOAD + steps
    (data / "test.txt").write_text(script + '\t\tdebug "ASTERLOOM_END"\n', encoding="utf-8")
    with (folder / "stdout.txt").open("wb") as out, (folder / "stderr.txt").open("wb") as err:
        result = subprocess.run(
            [engine, "--resources", engine.parent, "--config", folder,
             "--rngseed", str(SEED), "--test", TEST],
            cwd=folder, timeout=60, stdout=out, stderr=err,
        )
    if result.returncode or (folder / "stderr.txt").stat().st_size:
        raise ValueError(f"Engine exit {result.returncode}. Inspect {folder / 'stderr.txt'}")
    return read_observations((folder / "stdout.txt").read_text(encoding="utf-8"), labels)


def replay(engine: Path, folder: Path, save: bytes, patch: str, landings: int) -> tuple[list, bytes]:
    # A conversation pauses flight. Exercise it independently on a copy below.
    plugin = f'disable mission "{REMARKS}"\n' + patch
    steps = checkpoint(0)
    for i in range(1, landings + 1):
        steps += DEPART + LAND.format(index=i) + checkpoint(i)
    # Departure persists the actual post-settlement mission list for the next run.
    steps += DEPART
    labels = [f"s{i}_{name}" for i in range(landings + 1) for name in STATE_KEYS]
    observed = execute(engine, folder, save, plugin, steps, labels)
    states = []
    for i in range(landings + 1):
        state = {name: observed[f"s{i}_{name}"] for name in STATE_KEYS}
        if state["active14"] + state["done14"] != 1:
            raise ValueError(f"Inconsistent mission state in {folder}")
        states.append(state)
    result = (folder / "saves" / PILOT).read_bytes()
    if result == save:
        raise ValueError(f"No new engine save in {folder}")
    return states, result


def dialogue_probe(engine: Path, folder: Path, save: bytes, patch: str) -> bool:
    """Re-enable the original encounter and check its offer and on-offer effect."""
    steps = f'''		assert
			"flagship planet: Earth" == 1
			"{REMARKS}: offered" == 0
			"Successors: Ghosts Saajret Openness" == 0
'''
    steps += DEPART + '\t\tinput\n\t\t\tkey Return\n' * 2
    steps += observe("offered", f"{REMARKS}: offered")
    steps += observe("effect", "Successors: Ghosts Saajret Openness")
    values = execute(engine, folder, save, patch, steps, ["offered", "effect"])
    if values["offered"] != values["effect"]:
        raise ValueError(f"Encounter and side effect disagree in {folder}")
    return bool(values["offered"])


def run(archive: Path, source: Path, out: Path) -> dict:
    with archive.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != RELEASE_SHA:
            raise ValueError("Expected the original EndlessSky-win64-0.11.3.zip")
        handle.seek(0)
        with TemporaryDirectory(prefix="asterloom-") as temp, ZipFile(handle) as release:
            release.extractall(temp)
            return _run_matrix(Path(temp) / "Endless Sky.exe", source, out)


def _run_matrix(engine: Path, source: Path, out: Path) -> dict:
    if sha256(engine.read_bytes()).hexdigest() != ENGINE_SHA:
        raise ValueError("Expected the official Windows x64 0.11.3 executable")
    mission_path = engine.parent / MISSION_FILE
    content = checked_text(mission_path, CONTENT_SHA)
    variants = migrations(checked_text(source, MIGRATION_SHA))
    out.mkdir(parents=True, exist_ok=False)
    orders = settlement_orders()
    orders["marked"] = orders["stuck"]
    report = {
        "case": "endless-sky/ghosts-14-15", "release_sha256": RELEASE_SHA,
        "engine_sha256": ENGINE_SHA,
        "content_sha256_lf": CONTENT_SHA, "migration_source_sha256_lf": MIGRATION_SHA,
        "seed": SEED, "scope": "reduced settlement on Earth, synthetic pilot",
        "model_inference_used": False, "fixtures": {}, "variants": {},
    }
    snapshots = {}
    for name, order in orders.items():
        initial = initial_save(order, prevent=name == "marked")
        states, snapshot = replay(engine, out / "setup" / name, initial, "", 0)
        snapshots[name] = snapshot
        report["fixtures"][name] = {
            "order": order, "entered_at_start": True, "clear_on_complete": name != "marked",
            "state": states[0], "sha256": sha256(snapshot).hexdigest(),
        }
        print(f"{name:10} {' -> '.join(order)}  {states[0]}", flush=True)
    validate_fixtures(report["fixtures"])
    # The game cannot merge duplicate mission definitions from plugins.
    # Apply each variant to the original text in the temporary extraction.
    variants["upstream_guard"] = variants["upstream"]
    variants["active_only_guard"] = variants["active_only"]
    companion = initial_save(["q14"])
    for variant, patch in variants.items():
        encounter = guard_remarks(content) if variant.endswith("_guard") else content
        mission_path.write_text(encounter, encoding="utf-8")
        present = dialogue_probe(engine, out / variant / "companion_present", companion, patch)
        rows = {}
        for name, save in snapshots.items():
            folder = out / variant / name
            start = perf_counter()
            states, final_save = replay(engine, folder / "settlement", save, patch, 2)
            if states[0] != report["fixtures"][name]["state"]:
                raise ValueError(f"Unexpected state on reload in {folder}")
            first = dialogue_probe(engine, folder / "first_departure", save, patch)
            dialogue = dialogue_probe(engine, folder / "after_two_landings", final_save, patch)
            rows[name] = {
                "input_sha256": sha256(save).hexdigest(), "states": states,
                "first_dialogue": first, "final_dialogue": dialogue,
                "seconds": round(perf_counter() - start, 3),
            }
            print(f"{variant:16} {name:10} done14={states[-1]['done14']} "
                  f"entered={states[-1]['entered']} dialogue={first} -> {dialogue}", flush=True)
        report["variants"][variant] = {
            "rows": rows, "companion_dialogue": present,
            "policies": assess(rows, present),
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True, help="Official x64 0.11.3 archive")
    parser.add_argument("--migration-source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="New directory for traces and saves")
    args = parser.parse_args()
    try:
        out = args.out.resolve()
        report = run(args.zip.resolve(), args.migration_source.resolve(), out)
        with (out / "report.json").open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
        for name, variant in report["variants"].items():
            print(name, variant["policies"])
        print(out / "report.json")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"Replay incomplete: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
