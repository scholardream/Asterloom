"""Command line interface. Exit 0=passed, 1=findings, 2=input error, 3=inconclusive."""

from __future__ import annotations

import argparse
from importlib.resources import files
import json
from pathlib import Path
import sys

from . import __version__
from .explorer import analyze
from .model import ModelError, load_json, parse_world
from .planner import propose
from .repair import PatchError, make_proposal, verify_patch
from .report import render_html


def _write(path: str | Path, content: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # An explicit output never silently overwrites an existing artifact.
    with target.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _print_report(analysis, *, as_json: bool) -> None:
    if as_json:
        print(_json(analysis.to_dict()), end="")
        return
    report = analysis.to_dict(graph=False)
    print(f"Asterloom {__version__} | {report['title']}")
    print(f"Status: {report['status'].upper()} | states: {report['states_explored']} | transitions: {report['transitions']}")
    print(f"Search complete: {str(report['search_complete']).lower()}")
    for finding in report["findings"]:
        print(f"\n[{finding['code']}] {finding['message']}")
        if finding["witness"]:
            print("  Reproduce: " + " -> ".join(finding["witness"]))
        for quest, reasons in finding.get("blocked_quests", {}).items():
            print(f"  {quest}: {'; '.join(reasons)}")
    if report["goal_witness"]:
        print("\nEnding path: " + " -> ".join(report["goal_witness"]))
    if not report["findings"]:
        print("No supported violations found within this finite model.")


def _demo(destination: str) -> int:
    root = Path(destination)
    if root.exists() and any(root.iterdir()):
        raise ModelError("Demo output directory must be empty or new")
    document = json.loads(files("asterloom").joinpath("samples/shrine.json").read_text(encoding="utf-8"))
    template = json.loads(files("asterloom").joinpath("samples/shrine.patch.json").read_text(encoding="utf-8"))
    proposal = make_proposal(document, template["patch"], rationale=template["rationale"])
    repair = verify_patch(document, proposal, allowed_paths=["/quests/1/effects/items/silver_key"])
    outputs = {
        "shrine.json": _json(document), "repair.patch.json": _json(proposal),
        "shrine.fixed.json": _json(repair.document), "verification.json": _json(repair.to_dict()),
        "before.json": _json(repair.before.to_dict()), "after.json": _json(repair.after.to_dict()),
        "before.html": render_html(repair.before), "after.html": render_html(repair.after),
    }
    for name, content in outputs.items():
        _write(root / name, content)
    print(f"Demo written to {root.resolve()}")
    print("Before: SOFTLOCK | find_key -> light_shrine")
    print("Patch: /quests/1/effects/items/silver_key = 0")
    print(f"After: {repair.after.to_dict(graph=False)['status'].upper()}")
    print("Open before.html and after.html to inspect the evidence.")
    print("This demo uses a supplied patch, not a model-generated repair.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="asterloom", description="Trace quest failures. Verify scoped repairs.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run the complete offline softlock-and-repair example")
    demo.add_argument("--output-dir", default="artifacts/demo")
    check = commands.add_parser("check", help="Explore and check a quest model")
    check.add_argument("world")
    check.add_argument("--json", action="store_true", help="Print the full machine-readable report")
    check.add_argument("--html", help="Write a self-contained HTML report to a new file")
    check.add_argument("--max-states", type=int, default=50_000)
    for name in ("repair", "propose"):
        command = commands.add_parser(name, help="Verify a supplied patch" if name == "repair" else "Ask Ollama for a patch and verify it")
        command.add_argument("world")
        command.add_argument("--allow-path", action="append", required=True, help="Exact editable JSON pointer; repeat for multiple targets")
        command.add_argument("--max-states", type=int, default=50_000)
        command.add_argument("--output", required=True, help="New fixed-world file (repair) or proposal file (propose)")
        if name == "repair":
            command.add_argument("--patch", required=True)
        else:
            command.add_argument("--instruction", required=True)
            command.add_argument("--model", required=True, help="An already installed Ollama model; no automatic download")
            command.add_argument("--endpoint", default="http://localhost:11434")
            command.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            return _demo(args.output_dir)
        document = load_json(args.world)
        world = parse_world(document)
        if args.command == "check":
            analysis = analyze(world, max_states=args.max_states)
            if args.html:
                if Path(args.html).resolve() == Path(args.world).resolve():
                    raise ModelError("HTML output must not be the input document")
                _write(args.html, render_html(analysis))
            _print_report(analysis, as_json=args.json)
            return 3 if not analysis.complete else (1 if analysis.findings else 0)
        if Path(args.output).resolve() == Path(args.world).resolve():
            raise PatchError("Output must not be the input document")
        if Path(args.output).exists():
            raise PatchError("Output already exists; choose a new path")
        if args.command == "propose":
            if args.timeout <= 0:
                raise PatchError("timeout must be positive")
            baseline = analyze(world, max_states=args.max_states)
            proposal = propose(document, baseline, instruction=args.instruction, model=args.model,
                               allowed_paths=args.allow_path, endpoint=args.endpoint, timeout=args.timeout)
        else:
            proposal = load_json(args.patch)
        repair = verify_patch(document, proposal, allowed_paths=args.allow_path, max_states=args.max_states)
        _write(args.output, _json(proposal if args.command == "propose" else repair.document))
        print(_json(repair.to_dict()), end="")
        return 0
    except (ModelError, PatchError, ValueError, OSError) as exc:
        print(f"asterloom: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
