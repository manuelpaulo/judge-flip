---
name: judge-flip
description: "Audit an LLM judge with counterfactual evidence before trusting its scores: remove or swap the decisive evidence (the verdict should change) and add irrelevant passages or reorder them (it should not). Use when building or choosing an LLM-as-a-judge, grader, fact-checker or evaluator. Based on arXiv:2612.06967 (EvidenceFlip)."
---

# judge-flip

High accuracy on a fixed set does not show a judge follows the evidence
(arXiv:2612.06967). Test it with counterfactuals.

## Procedure

1. Write 10-50 items as JSONL (see `examples/fact-check.jsonl` in the
   repository): claim, evidence passages with ids, the decisive ids, the
   label, a `substitute` text for each decisive passage with the opposite
   meaning, `flip_label` and `deleted_label`.
2. Wrap the judge: either `--claude MODEL`, or a command that reads
   `{claim, evidence, labels, prompt}` as JSON on stdin and prints a label.
3. Run `python3 judge_flip.py items.jsonl --cmd "python3 my_judge.py" --out runs.jsonl`
   (next to this file), with two or three `--seed` values.
4. Report base accuracy next to sensitivity and invariance, and list the
   items that were right at base but wrong under a counterfactual.

## Example

```text
judge-flip: 12 items, 60 judgments
  base accuracy                  100.0%  (12/12)
    substitute, same citation     83.3%  (10/12)
    irrelevant padding            91.7%  (11/12)
  right at base, wrong under a counterfactual: 4 of 12 items
```

## Validation

The audit is useful when the oracle judge (perfect by construction) scores
100% on your items; check that first with a small command judge.

## If something goes wrong

- Parse success below 100%: the judge does not answer with one label; fix
  its prompt or output format before reading the other numbers.
- Items that mention real facts: substitution then tests evidence against
  prior knowledge; keep them separate from invented-entity items.
