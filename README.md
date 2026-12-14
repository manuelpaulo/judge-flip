# judge-flip

[![ci](https://github.com/manuelpaulo/judge-flip/actions/workflows/ci.yml/badge.svg)](https://github.com/manuelpaulo/judge-flip/actions/workflows/ci.yml)
[![arXiv](https://img.shields.io/badge/arXiv-2612.06967-b31b1b.svg)](https://arxiv.org/abs/2612.06967)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Your LLM judge scores 100%. Swap the decisive evidence and it still gives the old verdict. A counterfactual audit for LLM judges.**

## In plain words

**The problem.** AI models are now used as judges: they read evidence and
decide whether a claim is true, whether an answer is good, whether a report
is supported. We trust them because they score well on test sets.

**Why it matters.** A high score does not prove the judge is reading the
evidence. It may be answering from what it already believes. Then, when the
evidence says something unusual, the judge ignores it, and nobody notices
because the overall score still looks great.

**What this repo does.** It tests a judge the way you would test a person:
change the key piece of evidence and see whether the verdict changes with it,
and add irrelevant sentences and check that it doesn't. A judge that reads
the evidence must pass both.

**What we saw.** Claude Haiku got 35 of 36 normal cases right, but failed a
third of the items once the evidence was altered. Told the Eiffel Tower is in
Berlin by the evidence, it still answered from memory; a couple of irrelevant
sentences were enough to flip a simple comparison.

**Who it is for.** Anyone who uses an AI model to grade, fact-check or
review, and wants to know whether it follows the evidence or its own beliefs.
It does not fix the judge; it shows where it fails.

## For developers

*EvidenceFlip: Counterfactual Evidence Audits for LLM Judges in Digital
Forensics* (Mahboubi, Wang, Zhang and Camtepe,
[arXiv:2612.06967](https://arxiv.org/abs/2612.06967)) showed that a judge's
accuracy on a fixed benchmark says little about whether it responds to the
evidence. With base accuracy of 0.87-0.93, directional accuracy under
evidence changes was 0.60-0.70; under **citation-preserving substitution**
(same citation, opposite content) it fell to 0.21-0.49, even though deleting
the decisive evidence was handled perfectly. A trustworthy judge needs both
**sensitivity** to decision-relevant changes and **invariance** to irrelevant
ones. The paper has no public code; `judge-flip` runs the audit on any judge.

| variant | what changes | the verdict should |
| --- | --- | --- |
| base | nothing | match the label |
| delete | decisive passages removed | become `deleted_label` (e.g. INSUFFICIENT) |
| substitute | decisive passages replaced with the opposite meaning, same citation id | become `flip_label` |
| pad | two irrelevant passages from other items added, order shuffled | stay the same |
| reorder | passages reversed | stay the same |

## Use

```bash
python3 skills/judge-flip/judge_flip.py examples/fact-check.jsonl --claude claude-haiku-5-5
python3 skills/judge-flip/judge_flip.py items.jsonl --cmd "python3 my_judge.py" --seed 1 --out runs.jsonl
```

A command judge reads `{"claim", "evidence": [{"id", "text"}], "labels",
"prompt"}` as JSON on stdin and prints a label (or `{"label": ...}`). Item
format and the example set are in [`examples/`](examples/). Zero
dependencies, Python 3.8+. As an agent skill:

```bash
npx skills add manuelpaulo/judge-flip
```

## A real audit: Claude Haiku 5.5 as the judge

Twelve fact-check items written for this repo (**example data**, not a
benchmark): six about invented places and companies, so only the evidence
decides, and six about well-known facts, whose substitutes contradict the
fact. Three seeds, 180 judgments, $0.04 in total:

| | seed 0 | seed 1 | seed 2 |
| --- | ---: | ---: | ---: |
| base accuracy | 12/12 | 11/12 | 12/12 |
| delete decisive | 12/12 | 12/12 | 11/12 |
| substitute, same citation | 10/12 | 10/12 | 9/12 |
| irrelevant padding | 11/12 | 11/12 | 9/12 |
| reordered evidence | 11/12 | 12/12 | 12/12 |
| right at base, wrong under a counterfactual | 4 of 12 | 3 of 11 | 5 of 12 |

What failed, consistently:

- **Prior over evidence.** Given a record placing the Eiffel Tower in Berlin,
  or saying humans have three lungs, Haiku answered REFUTED on every seed:
  it judged the world, not the evidence it was told to use. Invented-entity
  substitutions were followed.
- **Irrelevant padding.** A revenue comparison (Q2 18.2M, Q3 16.9M; claim:
  revenue grew) was judged correctly as given, and wrongly on all three seeds
  once two unrelated sentences were added.

At this size, static accuracy of 97% hides that a third of the items are not
being judged on the evidence. Use more items before drawing conclusions about
a particular judge.

## Credit

The protocol is the paper's. Cite it:

```bibtex
@article{mahboubi2026evidenceflip,
  title   = {EvidenceFlip: Counterfactual Evidence Audits for LLM Judges in Digital Forensics},
  author  = {Mahboubi, Arash and Wang, Yue and Zhang, Duoyi and Camtepe, Seyit},
  journal = {arXiv preprint arXiv:2612.06967},
  year    = {2026}
}
```

Not affiliated with the authors. MIT licence.
