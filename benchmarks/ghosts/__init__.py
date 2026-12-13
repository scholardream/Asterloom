"""An Endless Sky case study. The engine supplies the observations."""

from asterloom.explorer import analyze
from asterloom.model import parse_world


def settlement_orders() -> dict[str, list[str]]:
    """Use Asterloom to find both a losing prefix and a successful order.

    The model starts at the destination after entry. Ordering is deliberately
    nondeterministic here. The engine will settle in serialized mission order.
    """
    report = analyze(parse_world({
        "schema_version": "1.0",
        "title": "Ghosts at settlement",
        "flags": {"entered": True},
        "quests": [
            {"id": "q14", "requires": {"flags": {"entered": True}}},
            {"id": "q15", "effects": {"flags": {"entered": False}}},
        ],
        "goals": ["q14", "q15"],
    })).to_dict(graph=False)
    prefix = next(f["witness"] for f in report["findings"] if f["code"] == "SOFTLOCK")
    success = report["goal_witness"]
    return {
        "stuck": prefix + [quest for quest in success if quest not in prefix],
        "finished": success,
    }


def validate_fixtures(fixtures: dict) -> None:
    """Stop if the reduced model fails to produce the predicted engine saves."""
    expected = {"stuck": (1, 0, 0), "finished": (0, 1, 0), "marked": (0, 1, 1)}
    for name, (active, done, entered) in expected.items():
        state = fixtures[name]["state"]
        if state != {"active14": active, "done14": done, "entered": entered, "migration": 0}:
            raise ValueError(f"Engine disagreed with the expected {name} setup: {state}")


def assess(rows: dict, companion_dialogue: bool) -> dict[str, bool]:
    """Check delayed repair, two mutually exclusive policies and immediate exposure."""
    stuck = rows["stuck"]["states"]
    finished = rows["finished"]["states"]
    marked = rows["marked"]["states"]
    common = (
        companion_dialogue is True
        and all(row["final_dialogue"] is False for row in rows.values())
        and all(row["states"][-1]["done14"] == 1 for row in rows.values())
        and stuck[-1]["entered"] == 1
        and all(state["done14"] == 1 for state in finished)
        and all(state == marked[0] for state in marked)
    )
    return {
        "preserve_finished": common and all(state == finished[0] for state in finished),
        "backfill_entry": common and finished[-1]["entered"] == 1,
        "quiet_first_departure": companion_dialogue is True and all(
            row["first_dialogue"] is False for row in rows.values()
        ),
    }
