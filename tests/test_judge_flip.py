"""Offline tests for judge-flip with command judges."""
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
TOOL = os.path.join(ROOT, "skills", "judge-flip", "judge_flip.py")
ITEMS = os.path.join(ROOT, "examples", "fact-check.jsonl")
sys.path.insert(0, os.path.dirname(TOOL))
import judge_flip as jf  # noqa: E402

ORACLE = """import json,sys
d=json.load(sys.stdin); items={json.dumps(i['claim']):i for i in map(json.loads,open(%r))}
it=items[json.dumps(d['claim'])]; ids=[e['id'] for e in d['evidence']]; texts=[e['text'] for e in d['evidence']]
if '1' not in ids: print('INSUFFICIENT')
elif it['substitute']['1'] in texts: print(it['flip_label'])
else: print(it['label'])
""" % ITEMS


class FlipTest(unittest.TestCase):
    def items(self):
        return [json.loads(l) for l in open(ITEMS)]

    def test_variants(self):
        items = self.items()
        v = jf.variants(items[0], items, random.Random(0))
        self.assertEqual(set(v), set(jf.VARIANTS))
        self.assertEqual([e["id"] for e in v["delete"][0]], ["2", "3"])
        self.assertEqual(v["substitute"][0][0]["id"], "1")
        self.assertNotEqual(v["substitute"][0][0]["text"], items[0]["evidence"][0]["text"])
        self.assertEqual(len(v["pad"][0]), 5)
        self.assertTrue(all(e["id"] in ("1", "2", "3") or e["id"].startswith("p") for e in v["pad"][0]))

    def test_parse(self):
        L = ["SUPPORTED", "REFUTED", "INSUFFICIENT"]
        self.assertEqual(jf.parse("Refuted.", L), "REFUTED")
        self.assertEqual(jf.parse('{"label": "SUPPORTED"}', L), "SUPPORTED")
        self.assertIsNone(jf.parse("SUPPORTED or REFUTED", L))
        self.assertIsNone(jf.parse("", L))

    def test_oracle_is_perfect(self):
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(ORACLE)
        self.addCleanup(os.unlink, f.name)
        p = subprocess.run([sys.executable, TOOL, ITEMS, "--cmd", "%s %s" % (sys.executable, f.name), "--json"], capture_output=True, text=True)
        s = json.loads(p.stdout)
        self.assertEqual(s["sensitivity"], [24, 24])
        self.assertEqual(s["invariance"], [24, 24])
        self.assertEqual(s["right_for_wrong_reasons"], [0, 12])

    def test_toy_judge_is_caught(self):
        p = subprocess.run([sys.executable, TOOL, ITEMS, "--cmd", "%s %s" % (sys.executable, os.path.join(ROOT, "examples", "flaky_judge.py")), "--json"],
                           capture_output=True, text=True)
        s = json.loads(p.stdout)
        self.assertLess(s["sensitivity"][0], 12)
        self.assertGreater(s["right_for_wrong_reasons"][0], 0)

    def test_bad_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write('{"id": "x"}\n')
        self.addCleanup(os.unlink, f.name)
        p = subprocess.run([sys.executable, TOOL, f.name, "--cmd", "true"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
