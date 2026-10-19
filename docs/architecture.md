# Architecture and scope

```mermaid
flowchart LR
  A[Quest JSON] --> B[Strict parser]
  B --> C[Finite-state explorer]
  C --> D[Witnesses and state graph]
  D --> E[CLI / HTML report]
  A --> F[Optional Ollama planner]
  D --> F
  G[Author instruction + allowed paths] --> F
  F --> H[Untrusted patch proposal]
  H --> I[Scope + fingerprint checks]
  I --> J[Full before / after analysis]
  J --> K[New output file + verification record]
```

The verifier requires no model. The planner cannot execute shell commands, edit files, choose new goals, increase inventory bounds, or expand its allowed edit scope. Planning and writing the repaired world are separate CLI commands.

| Module | Responsibility |
| --- | --- |
| `model.py` | Versioned input validation and atomic quest transition semantics |
| `explorer.py` | Reachable states, reverse goal reachability, shortest witness construction |
| `repair.py` | Canonical world fingerprint, edit limits, regression checks |
| `planner.py` | Optional structured-output Ollama request; no model loading or training |
| `report.py` | Escaped, self-contained evidence report with no remote resources |
| `cli.py` | Explicit outputs, exit codes, offline demo, propose/repair workflow |

## Complexity and evidence limits

The state graph can grow exponentially with the number of independent tasks. Even a large GPU does not remove that search complexity. The state cap is an explicit correctness boundary. The first implementation favors inspectable semantics over broad engine support.

The original shrine fixture is authored for demonstration. It is not evidence that a particular commercial game has a bug. Existing quest editors, static analyzers, model checking, and agent QA frameworks are relevant prior work. Asterloom's usefulness and differentiation need real user validation and comparisons.

## Prototype validation

Unit tests cover replayable witnesses, recovery paths, softlocks with remaining side content, finite inventory, state merging, multi-goal semantics, terminal endings, truncated search, scope restrictions, stale proposals, output preservation, HTML escaping, and the Ollama request/response boundary.

Provider tests use mock responses. The bundled demo uses a supplied patch. Live-model repair quality, engine compatibility, and production performance have not been established.
