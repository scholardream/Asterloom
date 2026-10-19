# Quest model 1.0

The executable parser in `asterloom/model.py` is the authority for this version. Unknown fields and duplicate JSON keys are rejected, rather than silently ignored.

```json
{
  "schema_version": "1.0",
  "title": "A small adventure",
  "flags": {"gate_open": false},
  "items": {"key": {"initial": 0, "max": 1}},
  "quests": [
    {"id": "find_key", "effects": {"items": {"key": 1}}},
    {
      "id": "open_gate",
      "requires": {"completed": ["find_key"], "items": {"key": 1}},
      "effects": {"items": {"key": -1}, "flags": {"gate_open": true}}
    }
  ],
  "goals": ["open_gate"]
}
```

## State and actions

A state contains a set of completed quest IDs, a boolean per declared flag, and an integer quantity per declared item. All quests start incomplete. IDs must match `[a-zA-Z][a-zA-Z0-9_-]*`.

A quest is a single, atomic action. It can complete at most once. Its `title` is optional display text. `requires` and `effects` default to empty objects.

- `requires.completed`: all listed quests must already be complete.
- `requires.flags`: each named flag must equal its specified boolean.
- `requires.items`: each quantity is a minimum holding, not a consumption.
- `effects.flags`: assign new boolean values.
- `effects.items`: signed changes to inventory; zero is permitted.

Every condition is conjunctive. A quest is disabled if an item effect would make a quantity negative or exceed its declared `max`; values are never clamped. All effects commit together. The parser distinguishes `true` from integer `1`.

`goals` is a non-empty array of existing quest IDs. **All** goals must be completed; this is not an OR of alternative endings. Goal states are terminal, so post-ending quests are reported as unreachable under this scope. Accepted failure endings, optional global invariants, time, spatial movement, random outcomes, repeatable tasks, and dynamic script callbacks are not modeled.

## Search and evidence

Breadth-first search merges states with identical completed quests, flags, and inventory, keeping a shortest path to each state. Reverse traversal from goal states identifies states that can still reach the goals. A `SOFTLOCK` witness crosses from that set into its complement. Finding witnesses are existential: the action *can* cause a softlock, not necessarily on every path.

Search is exhaustive only when `search_complete` is true. `--max-states` defaults to 50,000. If the limit prevents discovering another state, analysis returns `SEARCH_LIMIT_REACHED`, omits unreachability/softlock conclusions, and refuses to approve patches. A discovered goal path remains a valid positive witness even during incomplete exploration.

## Patch envelope

```json
{
  "schema_version": "1.0",
  "base_sha256": "SHA256_OF_CANONICAL_WORLD_JSON",
  "rationale": "The shrine checks possession but should not consume the key.",
  "patch": [
    {"op": "replace", "path": "/quests/1/effects/items/key", "value": 0}
  ]
}
```

The fingerprint is SHA-256 of UTF-8 JSON with sorted keys, `ensure_ascii=False`, and separators `(',', ':')`. Whitespace and object-key order do not change it; array order does. The included demo produces a ready-to-use envelope.

Supported operations are a **restricted subset** of JSON Patch: one to eight `replace` operations on distinct, existing scalar targets in `/quests/INDEX/(requires|effects)/(items|flags)/NAME`. Every path must be explicitly allowed by the caller and must retain its value type. No generic RFC 6902 implementation is implied.

Acceptance requires complete before/after search, reachable goals after repair, retention of every previously reachable quest, no new `(finding code, affected quests)` signature, and removal of at least one old signature. A repair can leave pre-existing findings; consult the returned `after.status`. These checks do not ensure that every original path survives or that every aspect of authorial intent is preserved.
