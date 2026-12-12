"""A toy judge for the offline tests: answers from the first passage only, ignoring citations."""
import json
import sys

d = json.load(sys.stdin)
ev = d["evidence"]
if not ev:
    print("INSUFFICIENT")
else:
    t = ev[0]["text"].lower()
    print("REFUTED" if any(w in t for w in (" not ", "no ", "second")) else "SUPPORTED")
