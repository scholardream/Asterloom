# Evaluation: separate correctness from model quality

## This release

`python -m benchmarks.run` executes authored synthetic fixtures with expected findings and bounded-search behavior. These are regression checks, not a held-out benchmark. Passing them says the implementation meets those examples; it does not estimate accuracy on real games.

## Build evidence before training

1. Interview authors using one candidate quest/dialogue ecosystem. Collect concrete incidents and check whether existing tools already solve them.
2. Specify the adapter's supported semantics and compare the model's replay to the real engine. Keep unsupported callbacks explicit.
3. Collect legally shareable tasks and fixes. Retain provenance, author intent, pre-fix configuration, executable reproduction, and review notes.
4. Split by source project and bug family before prompt or training iteration. Keep generated variants and shared ancestors in the same split.
5. Review false positives, especially intended failure endings, optional unreachable content, and missing engine semantics.

## Compare under equal constraints

| Method | Question |
| --- | --- |
| Rules/search only | Which faults and repairs can deterministic methods already handle? |
| Direct model edit | How often can the same model repair the configuration without execution feedback? |
| Retrieval + model | Does access to relevant intent/design documents improve proposal quality? |
| Verifier-guided model | Does executable feedback improve correctness at equal token/call budgets? |
| Trained small model, only if justified | Does targeted training improve held-out success and cost? |

Report valid patch rate, complete repair rate, new regressions, author-intent compliance, abstention/unsupported cases, false positives/negatives, latency, tokens, and cost. Keep model, quantization, prompt, context, tool-call budget, hardware, and model-world search budget in the run metadata. A verifier-accepted patch may still violate author intent, which needs an independent rubric and human review.

Synthetic cases should remain clearly labeled. Never count a deterministic supplied patch as a successful model proposal. Publish failed cases and uncertainty rather than only selected demonstrations.
