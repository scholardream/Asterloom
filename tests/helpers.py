from copy import deepcopy
from importlib.resources import files
import json


def shrine():
    return json.loads(files("asterloom").joinpath("samples/shrine.json").read_text(encoding="utf-8"))


def simple(quests=None, goals=None, flags=None, items=None):
    return {"schema_version": "1.0", "title": "Test world", "flags": flags or {},
            "items": items or {}, "quests": deepcopy(quests) if quests is not None else [{"id": "finish"}],
            "goals": goals or ["finish"]}
