# Contributing

Start with a reproducible quest case or a focused improvement to the existing model. Include expected behavior, actual behavior, legal data provenance, and commands to reproduce it. Label synthetic examples as synthetic.

Run:

```bash
python -m unittest discover -s tests -t . -v
python -m benchmarks.run
```

No real model, GPU, or API credentials are required for the test suite. Model-service contract tests use mocked responses. Keep the core dependency-free unless a new dependency solves a demonstrated problem.

An engine adapter proposal should document which engine conditions, callbacks, ordering, failure endings, and state transitions are representable, unsupported, or approximated. Include engine-side replay evidence before claiming compatibility.

Avoid benchmark contamination: keep cases from the same source project together and do not treat development fixtures as held-out evaluation. Contributions to this repository are under its MIT license; preserve applicable third-party notices.
