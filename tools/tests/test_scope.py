"""Tests for tools/runtime/scope.py and the check-prompts / ingest-findings commands.

Spec: a base under ~100k tokens keeps the full read; a larger one is scoped to the pages changed since
the commit in last-run.json, with linked pages, typed dependents and a whole-base search for each
changed passage as context, in prompts of at most 50k tokens. Each test runs on a copy of Lumen
(examples/lumen) in a throwaway git repository, with the size limits lowered so Lumen counts as large.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools" / "runtime" / "cli.py"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}

EXPENSES = "analytics-reference/finance/expense-tracking.md"
SALES_TAX = "analytics-reference/finance/sales-tax.md"
ARR = "analytics-reference/metrics/arr.md"
# Says what sales-tax.md says about Texas in other words, and links nothing.
PARAPHRASE = ("\n\nNote for the close: the state of Texas treats software subscriptions like ours as a "
              "data processing service, so only eighty percent of the price is subject to its sales tax.\n")


def git(kb: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(kb), *args], capture_output=True, text=True, check=True, env=GIT_ENV).stdout.strip()


def cli(kb: Path, *args: str, stdin: str = "") -> str:
    r = subprocess.run([sys.executable, str(CLI), *args[:1], str(kb), *args[1:]], input=stdin,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.kb = self.tmp / "kb"
        shutil.copytree(ROOT / "examples" / "lumen", self.kb)
        git(self.kb, "init", "-q")
        git(self.kb, "add", "-A")
        git(self.kb, "commit", "-qm", "base")
        self.base = git(self.kb, "rev-parse", "HEAD")
        self.limits({"full_read_tokens": 1000, "group_tokens": 40000})

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def limits(self, scope: dict):
        path = self.kb / "system" / "config.json"
        cfg = json.loads(path.read_text())
        cfg["scope"] = scope
        path.write_text(json.dumps(cfg))

    def watermark(self, check="semantic-integrity"):
        path = self.kb / "system" / "state" / "last-run.json"
        marks = json.loads(path.read_text())
        marks.setdefault("commits", {})[check] = self.base
        path.write_text(json.dumps(marks))

    def prompts(self, check="semantic-integrity") -> list[str]:
        out = self.tmp / "out"
        cli(self.kb, "check-prompts", check, str(out))
        return [f.read_text() for f in sorted(out.glob("*.md"))]

    def edit(self, rel: str, add: str):
        with open(self.kb / rel, "a") as f:
            f.write(add)

    def test_small_base_keeps_the_full_read(self):
        self.limits({})
        self.watermark()
        self.edit(EXPENSES, PARAPHRASE)
        [prompt] = self.prompts()
        self.assertNotIn("This run covers only the pages below", prompt)

    def test_no_recorded_commit_means_a_full_read(self):
        [prompt] = self.prompts()
        self.assertNotIn("This run covers only the pages below", prompt)

    def test_changed_page_gets_a_search_hit_no_link_leads_to(self):
        self.watermark()
        self.edit(EXPENSES, PARAPHRASE)
        [prompt] = self.prompts()
        changed, context = prompt.split("## Context")
        self.assertIn(f"### {EXPENSES}", changed)
        self.assertNotIn(f"### {SALES_TAX}", changed)
        self.assertIn(f"### {SALES_TAX}", context)  # found by the passage, not by an edge

    def test_semantic_integrity_puts_typed_dependents_first(self):
        self.watermark()
        self.edit(ARR, "\n\nARR excludes one-time fees.\n")
        sys.path.insert(0, str(ROOT / "tools" / "runtime"))
        sys.path.insert(0, str(ROOT / "tools"))
        import kb
        import scope
        docs = kb.load(self.kb)[0]
        dependents = {str(d.path.relative_to(self.kb)) for d in docs
                      if any(r in scope.DEPENDENCY_EDGES and t == "metric.arr" for r, t in d.edges())}
        self.assertGreater(len(dependents), 1)
        [group] = scope.plan(self.kb, self.base, "semantic-integrity")
        self.assertEqual(set(group["context"][:len(dependents)]), dependents)

    def test_groups_stay_under_the_token_limit_and_keep_every_changed_page(self):
        self.watermark()
        for rel in (EXPENSES, SALES_TAX, ARR):
            self.edit(rel, "\n\nA new sentence about close and tax.\n")
        self.limits({"full_read_tokens": 1000, "group_tokens": 9000})
        prompts = self.prompts()
        self.assertGreater(len(prompts), 1)
        for p in prompts:
            self.assertLessEqual(len(p) // 4, 9000)
        for rel in (EXPENSES, SALES_TAX, ARR):
            self.assertEqual(sum(f"### {rel}" in p.split("## Context")[0] for p in prompts), 1)

    def test_ingest_merges_parallel_replies_and_records_the_commit(self):
        reply = lambda w: json.dumps({"findings": [{"severity": "low", "kind": "contradiction", "where": w,
                                                    "message": "m", "evidence": ["quote"]}]})
        files = []
        for n, where in enumerate(["a.md", "b.md"]):
            f = self.tmp / f"{n}.reply"
            f.write_text(reply(where))
            files.append(str(f))
        cli(self.kb, "ingest-findings", "semantic-integrity", *files)
        report = json.loads((self.kb / "system/reports/semantic-integrity.json").read_text())
        self.assertEqual({f["where"] for f in report["findings"]}, {"a.md", "b.md"})
        marks = json.loads((self.kb / "system/state/last-run.json").read_text())
        self.assertEqual(marks["commits"]["semantic-integrity"], git(self.kb, "rev-parse", "HEAD"))
        self.assertIn("proactive-enrichment", marks)  # the other checks' timestamps stay


if __name__ == "__main__":
    unittest.main()
