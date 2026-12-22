"""Tests for tools/kb.py: the typed-edge graph standard.

Each test names the part of the spec it holds to: "node rule", "relations", "required edges",
"warnings", "migrate", "index" or "real knowledge bases". Run: python3 -m unittest discover -s tools/tests
"""
import datetime as dt
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import kb  # noqa: E402

TODAY = dt.date(2026, 12, 1)

FILES = {
    "analytics-reference/data/sources/stripe.md": """---
id: source.stripe
type: source
title: Stripe billing
owner: finance
status: reviewed
updated: 2026-10-01
system: stripe
---
Known issue: annual plans are billed upfront.
""",
    "analytics-reference/data/entities/customer.md": """---
id: entity.customer
type: entity
title: Customer account
owner: data
status: reviewed
updated: 2026-10-01
grain: one row per billing account
primary_key: stripe_customer_id
uses: [source.stripe]
---
""",
    "analytics-reference/data/certified-queries/fct-arr.md": """---
id: query.fct-arr
type: query
title: Certified daily ARR
owner: finance
status: reviewed
updated: 2026-10-01
certified_by: finance
certified_on: 2026-10-01
certified_sha: SHA
warehouse_object: analytics.fct_arr
reads: [source.stripe]
tables: [analytics.subscriptions]
---
```sql
select * from analytics.subscriptions
```
""",
    "analytics-reference/metrics/arr.md": """---
id: metric.arr
type: metric
title: Annual Recurring Revenue
owner: finance
status: reviewed
updated: 2026-10-01
unit: usd
grain: daily
computed_by: [query.fct-arr]
cites: [source.stripe]
uses: [entity.customer]
---
Computed only by [[query.fct-arr]]; see [[source.stripe]] and [[entity.customer]].
""",
    "analytics-reference/README.md": "A folder guide, not a node.\n",
    "execution/skills/answer/SKILL.md": """---
name: answer
description: Answer a metric question.
---
Use [[metric.arr]].
""",
    "execution/skills/answer/references/notes.md": "Beside a SKILL.md, so exempt.\n",
}


def build(overrides=None, remove=()):
    tmp = Path(tempfile.mkdtemp())
    files = dict(FILES)
    files.update(overrides or {})
    for name in remove:
        files.pop(name, None)
    sha = kb.sql_hash("```sql\nselect * from analytics.subscriptions\n```\n")
    for name, text in files.items():
        path = tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.replace("SHA", sha), encoding="utf-8")
    return tmp


def kinds(root):
    errors, warnings, _ = kb.check(root, TODAY)
    return {f.kind for f in errors}, {f.kind for f in warnings}


class Scratch(unittest.TestCase):
    def kb(self, overrides=None, remove=()):
        root = build(overrides, remove)
        self.addCleanup(shutil.rmtree, root)
        return root

    def edit(self, name, old, new):
        return {name: FILES[name].replace(old, new)}


class NodeRule(Scratch):
    def test_valid_base_has_no_errors(self):
        self.assertEqual(kinds(self.kb()), (set(), set()))

    def test_plain_file_is_not_a_node(self):  # spec: node rule
        root = self.kb({"analytics-reference/metrics/notes.md": "Just some notes.\n"})
        self.assertIn("not_a_node", kinds(root)[0])

    def test_plain_file_in_execution_is_not_a_node(self):
        root = self.kb({"execution/tooling/airflow.md": "How we run DAGs.\n"})
        self.assertIn("not_a_node", kinds(root)[0])

    def test_system_folder_is_never_scanned(self):
        root = self.kb({"system/prompts/shared.md": "plain\n", "system/state/x.md": "---\nbad\n"})
        self.assertEqual(kinds(root), (set(), set()))

    def test_attachment_warns_until_a_node_names_it(self):
        extra = {"analytics-reference/data/certified-queries/fct-arr.sql": "select 1"}
        self.assertIn("unlinked_attachment", kinds(self.kb(extra))[1])
        named = self.edit("analytics-reference/metrics/arr.md", "Computed only", "See fct-arr.sql. Computed only")
        named.update(extra)
        self.assertNotIn("unlinked_attachment", kinds(self.kb(named))[1])

    def test_missing_field(self):
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "owner: finance\n", ""))
        self.assertIn("missing_field", kinds(root)[0])


class Relations(Scratch):
    def test_unknown_verb(self):
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "cites:", "mentions:"))
        self.assertIn("unknown_verb", kinds(root)[0])

    def test_verb_on_wrong_node_types(self):  # spec: relation table
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "uses: [entity.customer]",
                                 "uses: [entity.customer]\nreads: [query.fct-arr]"))
        self.assertIn("bad_target", kinds(root)[0])

    def test_edge_to_missing_node(self):
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "cites: [source.stripe]", "cites: [source.nope]"))
        self.assertIn("broken_edge", kinds(root)[0])

    def test_dependency_up_a_level(self):
        root = self.kb(self.edit("analytics-reference/data/entities/customer.md", "uses: [source.stripe]",
                                 "uses: [metric.arr]"))
        self.assertIn("level", kinds(root)[0])

    def test_link_without_an_edge(self):
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "uses: [entity.customer]\n", ""))
        self.assertIn("undeclared_link", kinds(root)[0])

    def test_sql_table_not_listed(self):
        root = self.kb(self.edit("analytics-reference/data/certified-queries/fct-arr.md", "tables: [analytics.subscriptions]\n", "tables: [analytics.other]\n"))
        self.assertIn("sql_edge_missing", kinds(root)[0])

    def test_reviews_must_target_a_decision(self):
        analysis = """---
id: analysis.2026-q3
type: analysis
title: Q3 review
owner: finance
status: draft
updated: 2026-11-30
question: Did it work?
confidence: low
uses: [metric.arr]
reviews: metric.arr
---
"""
        root = self.kb({"analytics-reference/history/analyses/q3.md": analysis})
        self.assertIn("bad_target", kinds(root)[0])


class RequiredEdges(Scratch):
    def test_metric_needs_a_computing_path(self):
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "computed_by: [query.fct-arr]\n", ""))
        self.assertIn("missing_edge", kinds(root)[0])

    def test_tables_list_satisfies_a_metric(self):
        root = self.kb(self.edit("analytics-reference/metrics/arr.md", "computed_by: [query.fct-arr]\n", "tables: [analytics.subscriptions]\n"))
        self.assertNotIn("missing_edge", kinds(root)[0])

    def test_entity_needs_uses(self):
        root = self.kb(self.edit("analytics-reference/data/entities/customer.md", "uses: [source.stripe]\n", ""))
        self.assertIn("missing_edge", kinds(root)[0])


class Warnings(Scratch):
    def test_depends_on_warns_and_still_counts_as_an_edge(self):  # spec: warn for one release
        root = self.kb(self.edit("analytics-reference/data/entities/customer.md", "uses: [source.stripe]", "depends_on: [source.stripe]"))
        errors, warnings = kinds(root)
        self.assertEqual(errors, set())
        self.assertIn("depends_on", warnings)

    def test_edge_to_deprecated_node(self):
        root = self.kb(self.edit("analytics-reference/data/sources/stripe.md", "status: reviewed", "status: deprecated"))
        self.assertIn("deprecated_target", kinds(root)[1])

    def test_unlinked_mention(self):
        register = FILES["analytics-reference/data/sources/stripe.md"].replace(
            "source.stripe", "source.salesforce").replace("Stripe billing", "Salesforce CRM").replace(
            "Known issue", "Joins to Annual Recurring Revenue. Known issue")
        root = self.kb({"analytics-reference/data/sources/salesforce.md": register})
        self.assertIn("unlinked_mention", kinds(root)[1])


class Migrate(Scratch):
    LEGACY = """---
id: metric.arr
type: metric
title: Annual Recurring Revenue
owner: finance
status: reviewed
updated: 2026-10-01
unit: usd
grain: daily
implementation: query.fct-arr
depends_on: [query.fct-arr, source.stripe, entity.customer]
---
Computed by [[query.fct-arr]]. See also [[metric.sibling]].
"""
    SIBLING = FILES["analytics-reference/metrics/arr.md"].replace("metric.arr", "metric.sibling").replace(
        "Annual Recurring Revenue", "Sibling metric").replace("[[query.fct-arr]]; see [[source.stripe]] and [[entity.customer]]", "nothing")

    def test_migrate_types_depends_on_and_lists_untyped_links(self):  # spec: kb.py migrate
        root = self.kb({"analytics-reference/metrics/arr.md": self.LEGACY, "analytics-reference/metrics/sibling.md": self.SIBLING})
        changed, untyped = kb.migrate(root)
        self.assertEqual(changed, ["analytics-reference/metrics/arr.md"])
        text = (root / "analytics-reference/metrics/arr.md").read_text()
        self.assertIn("computed_by: [query.fct-arr]", text)
        self.assertIn("reads: [source.stripe]", text)
        self.assertIn("uses: [entity.customer]", text)
        self.assertNotIn("depends_on", text)
        self.assertNotIn("implementation", text)
        self.assertEqual(untyped, ["analytics-reference/metrics/arr.md: [[metric.sibling]]"])

    def test_migrate_moves_a_table_implementation_to_tables(self):
        legacy = self.LEGACY.replace("implementation: query.fct-arr", "implementation: analytics.fct_arr").replace("query.fct-arr, ", "")
        root = self.kb({"analytics-reference/metrics/arr.md": legacy})
        kb.migrate(root)
        self.assertIn("tables: [analytics.fct_arr]", (root / "analytics-reference/metrics/arr.md").read_text())


class Index(Scratch):
    def test_index_edges_carry_their_relation(self):  # spec: index.json edges carry their verb
        edges = kb.build_index(self.kb())["edges"]
        self.assertIn({"from": "metric.arr", "verb": "computed_by", "to": "query.fct-arr"}, edges)
        self.assertIn({"from": "skill.answer", "verb": "uses", "to": "metric.arr"}, edges)
        self.assertTrue(all(set(e) == {"from", "verb", "to"} for e in edges))


class RealKnowledgeBases(unittest.TestCase):
    def test_lumen_and_templates_pass(self):  # spec: Lumen migrated, 0 errors
        for name in ("examples/lumen", "templates"):
            errors, _, n = kb.check(ROOT / name, TODAY)
            self.assertEqual([str(e) for e in errors], [], name)
            self.assertGreater(n, 0)

    def test_bad_fixture_fails_on_plain_file_and_wrong_verb(self):  # spec: CI fixture
        errors, _, _ = kb.check(ROOT / "tools/tests/fixtures/bad-kb", TODAY)
        found = {f.kind for f in errors}
        self.assertTrue({"not_a_node", "unknown_verb", "bad_target"} <= found, found)

    def test_lumen_index_is_current(self):
        written = json.loads((ROOT / "examples/lumen/index.json").read_text())
        built = kb.build_index(ROOT / "examples/lumen")
        self.assertEqual(written["edges"], built["edges"])


if __name__ == "__main__":
    unittest.main()
