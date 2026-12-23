"""End-to-end tests for the jobs a new company runs (system/jobs/*.sh) and the promises the docs make.

Each test builds a knowledge base the way docs/07-adoption.md says to, in a throwaway Git repository, with
stand-ins for the agent and for GitHub's `gh`. No network, no LLM. Every test names a way setup used to fail.
"""
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LUMEN = ROOT / "examples" / "lumen"
CATALOG = {"columns": [["analytics", "orders", "order_id"], ["analytics", "orders", "amount"]]}
KEY_TABLES = """---
id: register.key-tables
type: register
title: Key tables and their columns
owner: data
status: reviewed
updated: 2026-12-01
system: warehouse
---
### analytics.orders
| Column | Description |
|---|---|
| `order_id` | One per order |
"""
FINDING = {"severity": "low", "kind": "vendor", "where": "analytics-reference/data/key-tables.md#note",
           "message": "A note is missing.", "proposed_fix": "Add the line: Loaded hourly.", "evidence": ["#data, today"],
           "recommended_action": "accept", "confidence": "high"}


class NewCompany(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.kb = self.tmp / "kb"
        shutil.copytree(ROOT / "templates", self.kb)
        shutil.copytree(LUMEN / "system", self.kb / "system", dirs_exist_ok=True)
        for lumens in ("reports", "fixtures", "state"):
            shutil.rmtree(self.kb / "system" / lumens)
        shutil.copytree(ROOT / "tools", self.kb / ".canonical" / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        cfg = json.loads((self.kb / "system/config.json").read_text())
        cfg.update(canonical_terms={})
        cfg["warehouse"]["schemas"] = ["analytics"]
        cfg["autonomy"]["reviewer_agent"] = []
        (self.kb / "system/config.json").write_text(json.dumps(cfg))
        (self.kb / "analytics-reference/data/key-tables.md").write_text(KEY_TABLES)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CANONICAL_", "PYTHONDONT")) and k not in ("AGENT_CMD", "FIX_AGENT_CMD", "WAREHOUSE_URL")}
        self.env.update(PATH=f"{self.bin}:{self.env['PATH']}", CANONICAL_DELIVERY="stdout",
                        CATALOG_CMD=f"echo '{json.dumps(CATALOG)}'")
        self.git("init", "-q", "-b", "main")
        self.commit("start")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=self.kb,
                              capture_output=True, text=True, check=True).stdout

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def script(self, name, body):
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + body)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return str(path)

    def job(self, name, *args, code=0, **env):
        r = subprocess.run([f"system/jobs/{name}", *args], cwd=self.kb, env={**self.env, **env}, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def report(self, check="schema-integrity"):
        return json.loads((self.kb / f"system/reports/{check}.json").read_text())["findings"]

    def kinds(self, check="schema-integrity"):
        return {f["kind"] for f in self.report(check)}

    # --- first run ---------------------------------------------------------------------------

    def test_first_schema_run_finds_the_undocumented_column(self):
        self.job("catalog.sh")
        self.job("pipeline.sh", "schema-integrity")
        self.assertEqual([f["where"] for f in self.report()], ["analytics.orders.amount"])

    def test_no_warehouse_is_a_finding_not_a_crash(self):
        self.job("catalog.sh", code=1, CATALOG_CMD="")
        self.job("run.sh", "schema-integrity")
        self.assertEqual(self.kinds(), {"no_catalog"})

    def test_a_bad_catalog_never_replaces_a_good_one(self):
        self.job("catalog.sh")
        self.job("catalog.sh", code=1, CATALOG_CMD="""echo '{"columns": null}'""")
        self.assertEqual(json.loads((self.kb / "system/state/catalog.json").read_text()), CATALOG)

    def test_a_key_tables_page_in_another_layout_is_reported(self):
        page = self.kb / "analytics-reference/data/key-tables.md"
        page.write_text(page.read_text().replace("### analytics.orders", "Orders table"))
        self.job("catalog.sh")
        self.job("run.sh", "schema-integrity")
        self.assertEqual(self.kinds(), {"no_key_tables"})

    # --- a bad merge -------------------------------------------------------------------------

    def test_bad_pages_become_findings_and_no_check_stops(self):
        (self.kb / "analytics-reference/plain.md").write_text("no frontmatter\n")
        (self.kb / "analytics-reference/broken.md").write_text("---\nid source.x\n---\n")
        (self.kb / "analytics-reference/links.md").write_text(
            "---\nid: source.links\ntype: source\ntitle: Links\nowner: unowned\nstatus: draft\nupdated: 2026-12-01\n"
            "system: x\n---\n[[metric.gone]] and [[metric.also-gone]]\n")
        self.job("catalog.sh")
        self.job("run.sh", "schema-integrity")
        self.assertLessEqual({"not_a_node", "broken_edge", "owner", "undocumented_column"}, self.kinds())
        broken = [f for f in self.report() if f["kind"] == "broken_edge"]
        self.assertEqual(len({f["id"] for f in broken}), 2)  # two broken links in one file, two codes
        self.job("run.sh", "semantic-integrity")
        self.job("run.sh", "cohesion-redundancy")

    # --- a failing agent ---------------------------------------------------------------------

    def test_a_failing_agent_is_reported_and_fails_the_run(self):
        out = self.job("pipeline.sh", "semantic-integrity", code=3, AGENT_CMD="false")
        self.assertIn("agent pass failed", out)
        out = self.job("pipeline.sh", "proactive-enrichment", code=3,
                       AGENT_CMD=self.script("chatty", "echo I could not do that\n"))
        self.assertIn("this check didn't run", out)

    def test_a_failing_reviewer_is_reported_too(self):
        cfg = self.kb / "system/config.json"
        c = json.loads(cfg.read_text())
        c["autonomy"]["reviewer_agent"] = ["schema-integrity"]
        cfg.write_text(json.dumps(c))
        self.job("catalog.sh")
        self.assertIn("no second opinion", self.job("pipeline.sh", "schema-integrity", code=3, AGENT_CMD="false"))

    # --- the run's pull request --------------------------------------------------------------

    def propose(self, **kw):
        origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        self.git("remote", "add", "origin", str(origin))
        self.script("gh", 'if [[ "$2" == list ]]; then echo ""; else echo https://example.test/pull/1; fi\n')
        reply = self.tmp / "reply.json"
        reply.write_text(json.dumps({"findings": [FINDING]}))
        agent = self.script("agent", f'cat "{reply}"\n')
        page = "analytics-reference/data/key-tables.md"
        edit = kw.get("edit", f'echo "Loaded hourly." >> {page}')
        ref = subprocess.run(["python3", "-c", "import sys; sys.path.insert(0, 'tools/runtime'); import ledger; "
                              f"print(ledger.finding_ref('proactive-enrichment', 'vendor', {FINDING['where']!r}))"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        fixes = json.dumps({"applied": [{"id": ref, "files": [page], "summary": "added the line"}], "skipped": []})
        fixer = self.script("fixer", f"{edit}\necho '{fixes}'\n")
        self.job("catalog.sh")  # what the workflow does first
        out = self.job("pipeline.sh", "proactive-enrichment", "--propose", code=kw.get("code", 0), AGENT_CMD=agent,
                       FIX_AGENT_CMD=fixer, CANONICAL_GH_TOKEN="x", CANONICAL_BASE_BRANCH="main")
        branches = subprocess.run(["git", "-C", str(origin), "branch"], capture_output=True, text=True, check=True).stdout
        return out, branches

    def test_pull_request_opens_with_the_catalog_and_vendored_tools_present(self):
        out, branches = self.propose()
        self.assertIn("https://example.test/pull/1", out)
        self.assertIn("kb-checks/proactive-enrichment-", branches)
        marks = json.loads((self.kb / "system/state/last-run.json").read_text())
        self.assertIn("proactive-enrichment", marks)  # the next check, and the cache step, still see it

    def test_an_existing_problem_does_not_block_the_fixes(self):
        (self.kb / "analytics-reference/plain.md").write_text("no frontmatter\n")
        self.commit("someone merged a plain file")
        self.assertIn("https://example.test/pull/1", self.propose()[0])

    def test_a_fix_that_adds_a_problem_is_refused(self):
        out, branches = self.propose(edit="echo '[[metric.gone]]' >> analytics-reference/data/key-tables.md", code=3)
        self.assertIn("discarding them", out)
        self.assertEqual(branches, "")

    def test_a_drafted_query_may_be_proposed_and_a_certified_one_may_not(self):
        page = self.kb / "analytics-reference/data/certified-queries/orders.md"
        text = ("---\nid: query.orders\ntype: query\ntitle: Orders\nowner: data\nstatus: draft\nupdated: 2026-12-01\n"
                "certified_by: {}\ncertified_on:\nwarehouse_object: analytics.orders\ntables: [analytics.orders]\n---\n")
        check = ["python3", ".canonical/tools/runtime/cli.py", "proposal-check", "."]
        env = {**self.env, "PYTHONDONTWRITEBYTECODE": "1"}
        for by, code in (("", 0), ("finance", 1)):
            page.write_text(text.format(by))
            r = subprocess.run(check, cwd=self.kb, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)

    # --- a large knowledge base --------------------------------------------------------------

    def prompts(self, **env):
        out = self.tmp / "prompts"
        r = subprocess.run(["python3", ".canonical/tools/runtime/cli.py", "check-prompts", ".", "semantic-integrity", str(out)],
                           cwd=self.kb, env={**self.env, **env}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout, r.stderr

    def large(self, commit):
        cfg = self.kb / "system/config.json"
        cfg.write_text(json.dumps({**json.loads(cfg.read_text()), "scope": {"full_read_tokens": 1}}))
        (self.kb / "system/state").mkdir(exist_ok=True)
        (self.kb / "system/state/last-run.json").write_text(json.dumps({"commits": {"semantic-integrity": commit}}))

    def test_a_commit_missing_from_a_shallow_clone_means_a_full_read(self):
        self.large("0" * 40)
        out, err = self.prompts()
        self.assertIn("full read", out)
        self.assertIn("full history", err)

    def test_a_full_read_can_be_forced(self):
        self.large(self.git("rev-parse", "HEAD").strip())
        self.assertIn("0 prompts", self.prompts()[0])
        self.assertIn("full read", self.prompts(CANONICAL_FULL_READ="true")[0])

    def test_nothing_changed_is_not_an_agent_failure(self):
        self.large(self.git("rev-parse", "HEAD").strip())
        self.assertIn("nothing to send", self.job("run.sh", "semantic-integrity", AGENT_CMD="false"))


class Promises(unittest.TestCase):
    def files(self):
        names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        return [ROOT / n for n in names if n.endswith((".md", ".sh", ".yml")) and (ROOT / n).is_file()]

    def test_documented_agent_commands_keep_the_equals_sign(self):
        # `claude -p --allowedTools Read "<prompt>"` takes the prompt as a tool name and fails.
        bad = [str(f.relative_to(ROOT)) for f in self.files() if re.search(r"--allowedTools ", f.read_text())]
        self.assertEqual(bad, [])

    def test_the_skills_in_templates_match_the_example(self):
        for name in ("process-documentation", "review-kb-checks"):
            rel = f"execution/skills/{name}/SKILL.md"
            self.assertEqual((ROOT / "templates" / rel).read_text(), (LUMEN / rel).read_text(), name)

    def test_links_inside_templates_survive_being_copied_out(self):
        for f in (ROOT / "templates").rglob("*.md"):
            for target in re.findall(r"\]\(([^)#\s]+)", f.read_text()):
                if "://" not in target:
                    path = (f.parent / target).resolve()
                    self.assertTrue(path.exists() and path.is_relative_to(ROOT / "templates"), f"{f.name}: {target}")


if __name__ == "__main__":
    unittest.main()
