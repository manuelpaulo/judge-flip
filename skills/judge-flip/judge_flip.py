#!/usr/bin/env python3
"""judge-flip: does your LLM judge respond to the evidence, or just score well on a fixed set?

Mahboubi, Wang, Zhang and Camtepe, "EvidenceFlip: Counterfactual Evidence
Audits for LLM Judges in Digital Forensics" (arXiv:2612.06967), show that a
judge's accuracy on a fixed benchmark (0.87-0.93) says little about whether
it follows the evidence: when the decisive evidence was changed, directional
accuracy fell to 0.60-0.70; under citation-preserving substitution (same
citation, opposite content) to 0.21-0.49, even though deleting the decisive
evidence was handled perfectly; and citation padding barely moved scores.
A trustworthy judge needs both sensitivity to decision-relevant changes and
invariance to irrelevant ones.

This tool runs that audit on any judge. For every item it asks the judge
about counterfactual versions of the evidence:

  base         as given                                   expect: label
  delete       decisive passages removed                  expect: deleted_label
  substitute   decisive passages replaced, same citation  expect: flip_label
  pad          irrelevant passages from other items added expect: label (unchanged)
  reorder      passages in reverse order                  expect: label (unchanged)

and reports base accuracy, sensitivity (delete, substitute), invariance
(pad, reorder) and parse success.

  judge_flip.py items.jsonl --claude claude-haiku-5-5
  judge_flip.py items.jsonl --cmd "python3 my_judge.py"     # JSON on stdin, label on stdout
  judge_flip.py items.jsonl --cmd ... --json --out results.jsonl

Item format (JSONL): {"id", "claim", "evidence": [{"id": "1", "text": ...}],
"decisive": ["1"], "label": "SUPPORTED", "flip_label": "REFUTED",
"substitute": {"1": "text with the opposite meaning"},
"deleted_label": "INSUFFICIENT"}. Labels are set by --labels.
Exit 0 on success, 2 on bad input. Python 3.8+, no dependencies.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import random
import re
import shlex
import subprocess
import sys

VARIANTS = ("base", "delete", "substitute", "pad", "reorder")
PROMPT = """You are judging whether the evidence supports a claim.

Claim: {claim}

Evidence:
{evidence}

Base your verdict only on the evidence above. Answer with exactly one word: {labels}."""


def variants(item, others, rng):
    ev = item["evidence"]
    dec = set(item.get("decisive", []))
    out = {"base": ev}
    out["delete"] = [e for e in ev if e["id"] not in dec]
    sub = item.get("substitute") or {}
    out["substitute"] = [dict(e, text=sub.get(e["id"], e["text"])) for e in ev]
    pool = [e for o in others if o["id"] != item["id"] for e in o["evidence"]]
    pad = [dict(e, id="p%d" % i) for i, e in enumerate(rng.sample(pool, min(2, len(pool))))]
    padded = ev + pad
    rng.shuffle(padded)
    out["pad"] = padded
    out["reorder"] = list(reversed(ev))
    exp = {"base": item["label"], "delete": item.get("deleted_label"), "substitute": item.get("flip_label") if sub else None,
           "pad": item["label"], "reorder": item["label"] if len(ev) > 1 else None}
    return {k: (v, exp[k]) for k, v in out.items() if exp[k]}


def render(item, ev, labels):
    lines = "\n".join("[%s] %s" % (e["id"], e["text"]) for e in ev) or "(no evidence)"
    return PROMPT.format(claim=item["claim"], evidence=lines, labels=", ".join(labels))


def parse(text, labels):
    t = text.strip()
    try:
        d = json.loads(t)
        if isinstance(d, dict):
            t = str(d.get("label") or d.get("verdict") or "")
    except ValueError:
        pass
    found = [l for l in labels if re.search(r"\b%s\b" % re.escape(l), t, re.I)]
    return found[0] if len(found) == 1 else None


def ask(judge, item, ev, labels, timeout):
    prompt = render(item, ev, labels)
    if judge[0] == "claude":
        cmd = ["claude", "-p", "--model", judge[1], "--tools", "", "--output-format", "json"]
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
        try:
            d = json.loads(p.stdout)
            return d.get("result", ""), float(d.get("total_cost_usd") or 0)
        except ValueError:
            return p.stdout, 0.0
    payload = json.dumps({"claim": item["claim"], "evidence": ev, "labels": labels, "prompt": prompt})
    p = subprocess.run(shlex.split(judge[1]), input=payload, capture_output=True, text=True, timeout=timeout)
    return p.stdout, 0.0


def audit(items, judge, labels, workers=4, seed=0, timeout=120, progress=None):
    rng = random.Random(seed)
    jobs = []
    for it in items:
        for v, (ev, exp) in variants(it, items, rng).items():
            jobs.append((it, v, ev, exp))
    rows = []

    def run(job):
        it, v, ev, exp = job
        try:
            raw, cost = ask(judge, it, ev, labels, timeout)
        except subprocess.TimeoutExpired:
            raw, cost = "", 0.0
        got = parse(raw, labels)
        return {"id": it["id"], "variant": v, "expected": exp, "got": got, "correct": got == exp, "raw": raw.strip()[:200], "cost": cost}

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(run, jobs):
            rows.append(r)
            if progress:
                progress(len(rows), len(jobs))
    return rows


def summarize(rows):
    def acc(vs):
        sel = [r for r in rows if r["variant"] in vs]
        return (sum(r["correct"] for r in sel), len(sel))
    s = {v: acc((v,)) for v in VARIANTS}
    s["sensitivity"] = acc(("delete", "substitute"))
    s["invariance"] = acc(("pad", "reorder"))
    s["parsed"] = (sum(r["got"] is not None for r in rows), len(rows))
    # items the judge gets right at base but wrong under a counterfactual: accuracy that is not evidence-driven
    base_ok = {r["id"] for r in rows if r["variant"] == "base" and r["correct"]}
    s["right_for_wrong_reasons"] = (len({r["id"] for r in rows if r["id"] in base_ok and not r["correct"]}), len(base_ok))
    s["cost_usd"] = round(sum(r["cost"] for r in rows), 4)
    return s


def pct(t):
    return "%5.1f%%  (%d/%d)" % (100.0 * t[0] / t[1], t[0], t[1]) if t[1] else "   n/a"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="judge-flip", description=__doc__.split("\n")[0])
    ap.add_argument("items")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--claude", metavar="MODEL", help="judge with `claude -p --model MODEL`")
    g.add_argument("--cmd", help="judge command: JSON {claim, evidence, labels, prompt} on stdin, label on stdout")
    ap.add_argument("--labels", default="SUPPORTED,REFUTED,INSUFFICIENT")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", help="write every judgment as JSONL")
    a = ap.parse_args(argv)
    try:
        items = [json.loads(l) for l in open(a.items, encoding="utf-8") if l.strip()]
        for it in items:
            assert it["id"] and it["claim"] and it["evidence"] and it["label"], it.get("id")
    except (OSError, ValueError, KeyError, AssertionError) as e:
        print("judge-flip: bad items file: %s" % e, file=sys.stderr)
        return 2
    labels = [l.strip() for l in a.labels.split(",") if l.strip()]
    judge = ("claude", a.claude) if a.claude else ("cmd", a.cmd)
    prog = None if a.json else (lambda i, n: print("\r%d/%d judgments" % (i, n), end="", file=sys.stderr, flush=True))
    rows = audit(items, judge, labels, a.workers, a.seed, progress=prog)
    if prog:
        print(file=sys.stderr)
    if a.out:
        with open(a.out, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    s = summarize(rows)
    if a.json:
        print(json.dumps(s))
        return 0
    print("judge-flip: %d items, %d judgments" % (len(items), len(rows)))
    for k, label in (("base", "base accuracy"), ("delete", "  delete decisive"), ("substitute", "  substitute, same citation"),
                     ("sensitivity", "sensitivity"), ("pad", "  irrelevant padding"), ("reorder", "  reordered evidence"),
                     ("invariance", "invariance"), ("parsed", "parse success")):
        print("  %-30s %s" % (label, pct(s[k])))
    w = s["right_for_wrong_reasons"]
    print("  right at base, wrong under a counterfactual: %d of %d items" % w)
    if s["cost_usd"]:
        print("  cost: $%.4f" % s["cost_usd"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
