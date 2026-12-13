# Asterloom · 星织

**Trace the story. Mend the path.**

[![Tests](https://github.com/scholardream/Asterloom/actions/workflows/tests.yml/badge.svg)](https://github.com/scholardream/Asterloom/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-8ab8a0)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-d3bc83)](LICENSE)

[中文说明](docs/README.zh-CN.md) · [Model format](docs/model-format.md) · [Architecture & limits](docs/architecture.md) · [Evaluation plan](docs/evaluation.md)

Asterloom checks a small, explicit game-quest model, finds paths that leave the player unable to reach the ending, and verifies scoped repairs. Every softlock finding includes a replayable action sequence and the resulting state.

**Status: experimental prototype.** The core reads Asterloom JSON. The engine experiment below uses a dedicated adapter for one historical case. The offline demo uses a supplied patch. An optional Ollama planner can propose a patch. An independent verifier checks whether it improves the modeled world.

**[Engine replay · 真实引擎案例](benchmarks/ghosts/)** — A companion speaks after leaving the ship. Five repair options face the same three saves in Endless Sky. [Review the measurements](benchmarks/ghosts/README.md) offline or rerun the official engine on Windows.

![Asterloom evidence report showing the shrine softlock and its reachable-state graph](docs/assets/demo.png)

## Run the complete demo

Python 3.11 or newer is enough. The core has **zero runtime dependencies**, and the demo needs no GPU, model, API key, or network connection.

This requirement applies to the offline verifier and demo. Optional model inference and future fine-tuning use separate environments. There is no training pipeline in this release; see the [first-training plan (Chinese)](docs/training-plan.zh-CN.md).

```bash
git clone https://github.com/scholardream/Asterloom.git
cd Asterloom
python -m asterloom demo
```

```text
Before: SOFTLOCK | find_key -> light_shrine
Patch: /quests/1/effects/items/silver_key = 0
After: PASSED
```

Open `artifacts/demo/before.html` and `artifacts/demo/after.html`. These self-contained reports include findings, a state graph, and the evidence behind each state. The directory also contains the original world, repaired world, patch, and JSON reports. To run the demo again, choose a new directory with `--output-dir`; existing artifacts are preserved.

**The example:** the player can spend the only silver key at an optional shrine, then cannot open the observatory gate. The intended fix makes the shrine require the key without consuming it. Verification confirms that all previously reachable quests remain reachable and that no reachable pre-ending state is stranded.

## Inspect and repair a world

```bash
python -m asterloom check asterloom/samples/shrine.json
python -m asterloom check asterloom/samples/shrine.json --json
python -m asterloom check asterloom/samples/shrine.json --html artifacts/report.html

python -m asterloom repair artifacts/demo/shrine.json --patch artifacts/demo/repair.patch.json --allow-path /quests/1/effects/items/silver_key --output artifacts/shrine.repaired.json
```

The patch's `base_sha256` must match the current world. Only **existing item/flag preconditions or effects** at the exact allowed JSON pointers can change. Goals, quest IDs, titles, inventory capacities, and arbitrary files cannot be patched. Output is written to a new file; the input is preserved.

Exit codes: `0` passed, `1` findings, `2` invalid input/failed repair, `3` incomplete search. A capped search never claims that a quest is unreachable or a softlock is proven.

## Optional model-proposed repair

Start [Ollama](https://ollama.com/) and install a model of your choice separately. Use its exact installed name; Asterloom does not download or train a model.

```bash
python -m asterloom propose asterloom/samples/shrine.json --model YOUR_INSTALLED_MODEL --instruction "The optional shrine must require the silver key but must not consume it." --allow-path /quests/1/effects/items/silver_key --output artifacts/model.patch.json
```

The default endpoint is `http://localhost:11434`. `--endpoint` selects another Ollama origin. The selected service receives the world, findings, allowed paths, and instruction. Structured output is requested through [Ollama's chat API](https://docs.ollama.com/api/chat). The proposal is saved **only after verification succeeds**. Apply it separately with `repair` to produce a new world.

Provider contract/error behavior is tested with mocked responses. No live-model success rate is claimed in this release.

## Supported checks

| Finding | Meaning |
| --- | --- |
| `SOFTLOCK` | There is an initially solvable world and a reachable action that enters a state from which the declared goals cannot be completed. |
| `GOAL_UNREACHABLE` | No legal action sequence can complete all declared goals. |
| `UNREACHABLE_QUEST` | A quest cannot complete on any path before the declared ending; optional dead content is also reported. |
| `SEARCH_LIMIT_REACHED` | Exploration stopped at its state budget. The result is inconclusive. |

Quests complete once, conditions are ANDed, flags are boolean, and inventory has explicit bounds. All goals must be completed, and goal states end exploration. A softlock can still allow side quests; it does not have to be a state with no legal actions. See the [precise semantics](docs/model-format.md).

## Development

```bash
python -m unittest discover -s tests -t . -v
python -m benchmarks.run --output artifacts/benchmark.json
```

Optional editable installation adds the `asterloom` shell command:

```bash
python -m pip install -e .
asterloom --help
```

`benchmarks.run` checks authored synthetic fixtures. The separate Ghosts replay exercises one historical mechanism in a reduced engine scenario. Neither measures production accuracy. Tests and the demo do not call a paid service. The evaluation plan separates correctness tests from future held-out engine projects and model comparisons.

## Next milestones

- Validate the problem against real authoring workflows and compare existing diagnostic tools.
- Extend the [Ghosts replay](benchmarks/ghosts/) to an independently sourced quest family and document unsupported engine behavior.
- Build independently reviewed failure cases and separate development/evaluation splits.
- Compare rules/search, direct model editing, and verifier-guided model editing under the same edit budget.

Contributions are welcome; start with [CONTRIBUTING.md](CONTRIBUTING.md). Code is [MIT-licensed](LICENSE). Third-party engines, models, and data retain their own licenses. Asterloom is an independent project with no affiliation with a game studio.
