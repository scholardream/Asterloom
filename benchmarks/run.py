"""Run synthetic regression fixtures. No inference or paid services are used."""

import argparse
from importlib.resources import files
import json
from pathlib import Path
import time

from asterloom.explorer import analyze
from asterloom.model import parse_world


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output")
    args = parser.parse_args()
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    results = []
    for case in cases:
        if "sample" in case:
            document = json.loads(files("asterloom").joinpath("samples", case["sample"]).read_text(encoding="utf-8"))
        else:
            document = case["world"]
        start = time.perf_counter()
        report = analyze(parse_world(document), max_states=case.get("max_states", 50_000))
        elapsed = (time.perf_counter() - start) * 1000
        observed = sorted([[finding["code"], finding["quests"]] for finding in report.findings])
        passed = observed == sorted(case["expected"])
        results.append({"id": case["id"], "source": case["source"], "passed": passed,
                        "expected": case["expected"], "observed": observed,
                        "search_complete": report.complete, "states": len(report.states),
                        "duration_ms": round(elapsed, 3)})
        print(f"{'PASS' if passed else 'FAIL'} {case['id']} ({len(report.states)} states)")
    output = {"description": "Authored synthetic regression fixtures; not held-out or real-engine evaluation.",
              "model_inference_used": False, "cases": results,
              "passed": sum(case["passed"] for case in results), "total": len(results)}
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as handle:
            json.dump(output, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    print(f"{output['passed']}/{output['total']} synthetic fixtures matched expected findings.")
    return 0 if all(case["passed"] for case in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
