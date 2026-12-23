#!/usr/bin/env python3
"""Check 1 — Schema integrity (run daily).

Verifies that the knowledge base still matches the live warehouse:
  1. Every table mentioned anywhere in the knowledge base still exists.
  2. Every column documented for a key table still exists.
  3. Every column that exists in a key table is documented somewhere.
And that it still holds together as a graph:
  4. Everything `tools/kb.py check` finds that needs a person: broken links, plain files, missing owners,
     SQL edited after certification, decisions past their review date, stale drafts. No pull request is
     blocked on these; the daily run is what catches one that was merged.

The warehouse catalog is one information_schema query (see system/config.json →
warehouse.catalog_query). In production, the job runner fetches it through the
warehouse MCP or CLI and passes it here as JSON. Everything after that is
deterministic, so results are reproducible and cheap.

Usage:
    python3 tools/checks/schema_integrity.py <kb_root> --catalog catalog.json [--strict]

catalog.json: {"columns": [[schema, table, column], ...]}. If the file doesn't exist, 1-3 are skipped and
reported as one `no_catalog` finding.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import re
from collections import defaultdict
from pathlib import Path

from common import Finding, exit_code, full_text, kb, load_config, load_docs, rel, write_report

HEADING = re.compile(r"^#{2,4}\s+`?([a-z0-9_]+\.[a-z0-9_]+)`?\s*$", re.M)
COLUMN_ROW = re.compile(r"^\|\s*`([a-z0-9_]+)`\s*\|", re.M)
BACKTICKED = re.compile(r"`([a-z][a-z0-9_]*)`")

# kb.py warnings that become findings, with their severity. Every kb.py error is `high`. The rest are left to
# other checks (unlinked_mention is semantic integrity's) or are only advice (orphan, depends_on).
GRAPH_WARNINGS = {"certification": "high", "owner": "medium", "review_overdue": "medium", "review_missing": "medium",
                  "deprecated_target": "medium", "stale_draft": "low", "unlinked_attachment": "low"}
GRAPH_FIX = {
    "not_a_node": "Give the file frontmatter, or move it out of the two scanned folders. The `process-documentation` skill does this.",
    "broken_edge": "Point it at the node's current id, or remove it.",
    "undeclared_link": "Add the edge to the frontmatter (`uses`, `see_also`, or a more specific relation).",
    "certification": "The query's owner reviews the SQL and re-certifies it (`kb.py sql-hash` prints the new certified_sha).",
    "owner": "Name the person or team accountable for it.",
    "review_overdue": "Review the decision: write an analysis with `reviews`, then set its outcome.",
    "review_missing": "Write the review as an analysis with `reviews` pointing at the decision.",
    "stale_draft": "Its owner reviews it, or deletes it.",
    "deprecated_target": "Point it at the replacement.",
    "unlinked_attachment": "Name the file in the node it belongs to, or delete it.",
}
SUBJECT = re.compile(r"\[\[([^\]]+)\]\]|'([^']+)'|(?:reads|names) ([a-z0-9_]+\.[a-z0-9_]+)")


def graph_findings(root: Path) -> list[Finding]:
    """What `kb.py check` says about the knowledge base, as findings with stable reference codes."""
    errors, warnings, _ = kb.check(root, dt.date.today())
    out: dict[tuple[str, str], Finding] = {}
    for f, severity in [(e, "high") for e in errors] + [(w, GRAPH_WARNINGS.get(w.kind)) for w in warnings]:
        if severity is None:
            continue
        # `where` makes the reference code, so two broken links in one file need two different ones.
        m = SUBJECT.search(f.message)
        subject = next((g for g in m.groups() if g), "") if m and f.kind not in ("certification", "not_a_node") else ""
        where = f"{f.where}#{subject}" if subject else f.where
        known = out.get((f.kind, where))
        if known:
            known.evidence.append(f.message)
            continue
        out[(f.kind, where)] = Finding(severity, f.kind, where, f"`{f.where}`: {f.message}",
                                       GRAPH_FIX.get(f.kind, "Correct the frontmatter; `kb.py check` explains the rule."),
                                       [f"`{f.where}`: {f.message}"])
    return list(out.values())


def load_catalog(path: Path) -> dict[str, set[str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    tables: dict[str, set[str]] = defaultdict(set)
    for schema, table, column in data["columns"]:
        tables[f"{schema}.{table}".lower()].add(column.lower())
    return tables


def key_table_docs(text: str) -> dict[str, set[str]]:
    """Parse '### schema.table' sections followed by '| `column` |' rows."""
    docs: dict[str, set[str]] = {}
    matches = list(HEADING.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        docs[m.group(1).lower()] = set(COLUMN_ROW.findall(text[m.end() : end]))
    return docs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kb_root", type=Path)
    ap.add_argument("--catalog", type=Path, required=True)
    ap.add_argument("--strict", action="store_true", help="exit 1 if any high-severity finding")
    args = ap.parse_args()

    root = args.kb_root
    config = load_config(root)
    findings = graph_findings(root)
    if not args.catalog.exists():
        findings.append(Finding("high", "no_catalog", "warehouse",
                                "No warehouse catalog, so tables and columns weren't checked against the warehouse",
                                "Set CATALOG_CMD or WAREHOUSE_URL for system/jobs/catalog.sh, and see the run's log if one is set."))
        write_report(root, "schema-integrity", "Schema integrity report", findings,
                     {"tables_referenced": 0, "tables_in_catalog": 0})
        return exit_code(findings, args.strict)
    catalog = load_catalog(args.catalog)
    docs = load_docs(root)
    schemas = config["warehouse"]["schemas"]
    table_ref = re.compile(r"\b(" + "|".join(map(re.escape, schemas)) + r")\.([a-z0-9_]+)\b")

    # 1. Every referenced table still exists.
    refs: dict[str, list[str]] = defaultdict(list)
    for d in docs:
        for lineno, line in enumerate(full_text(d).splitlines(), 1):
            for schema, table in table_ref.findall(line):
                refs[f"{schema}.{table}"].append(f"{rel(root, d)}:{lineno}")
    query_paths = {rel(root, d) for d in docs if d.type == "query"}
    for table, places in sorted(refs.items()):
        if table in catalog:
            continue
        schema = table.split(".")[0]
        candidates = [t for t in catalog if t.startswith(schema + ".")]
        close = difflib.get_close_matches(table, candidates, n=1, cutoff=0.75)
        fix = (f"It looks like it was renamed to `{close[0]}`. Update the references and re-validate."
               if close else "Find what replaced it (check recent pipeline PRs) or deprecate the references.")
        certified = sorted({p.split(":")[0] for p in places} & query_paths)
        if certified:
            # A certified query is affected: only its owner can change it, by re-certifying.
            fix += " A certified query uses it, so its owner must re-certify: " + ", ".join(f"`{c}`" for c in certified) + "."
        findings.append(
            Finding(
                severity="high",
                kind="missing_table",
                where=table,
                message=f"`{table}` is referenced in the knowledge base but no longer exists in the warehouse",
                proposed_fix=fix,
                evidence=[f"referenced at `{p}`" for p in places],
                recommended_action="accept" if close and not certified else "refine",
                confidence="medium" if close and not certified else "high",
            )
        )

    # 2 + 3. Key tables: documented columns exist, and existing columns are documented.
    register_id = config.get("key_tables_register")
    register = next((d for d in docs if d.id == register_id), None)
    if register is None:
        findings.append(Finding("medium", "no_key_tables", register_id or "(unset)",
                                "No key-tables register found, so column coverage can't be checked",
                                "Copy Canonical's templates/blanks/key-tables.md into analytics-reference/data/ and list your key tables."))
    elif not key_table_docs(register.body):
        findings.append(Finding("medium", "no_key_tables", register_id,
                                f"The key-tables register `{rel(root, register)}` lists no tables in the format this check reads, "
                                "so column coverage wasn't checked",
                                "Give each table a `### schema.table` heading, then one `| `column` | description |` row per column."))
    else:
        documented_anywhere = set()
        for d in docs:
            documented_anywhere |= set(BACKTICKED.findall(full_text(d)))
        for table, documented in sorted(key_table_docs(register.body).items()):
            where = rel(root, register)
            live = catalog.get(table)
            if live is None:
                continue  # already reported as missing_table
            for col in sorted(documented - live):
                close = difflib.get_close_matches(col, sorted(live - documented), n=1, cutoff=0.5)
                findings.append(Finding(
                    "high", "missing_column", f"{table}.{col}",
                    f"Documented column `{table}.{col}` no longer exists",
                    f"Looks renamed to `{close[0]}`; update the register and any queries." if close
                    else "Remove it from the register, and check queries that use it.",
                    [f"documented in `{where}`"],
                    recommended_action="accept" if close else "refine",
                ))
            for col in sorted(live - documented):
                if col in documented_anywhere:
                    continue
                findings.append(Finding(
                    "medium", "undocumented_column", f"{table}.{col}",
                    f"Key table column `{table}.{col}` exists in the warehouse but isn't documented anywhere",
                    f"Add a row for `{col}` under `### {table}` in `{where}`, with a description.",
                ))

    write_report(root, "schema-integrity", "Schema integrity report", findings,
                 {"tables_referenced": len(refs), "tables_in_catalog": len(catalog)})
    return exit_code(findings, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
