#!/usr/bin/env python3
"""Canonical tool: validate, index and migrate a knowledge base.

Usage:
    python3 tools/kb.py check <kb_root> [--today YYYY-MM-DD]
    python3 tools/kb.py index <kb_root>
    python3 tools/kb.py migrate <kb_root>        rewrite depends_on / implementation as typed edges
    python3 tools/kb.py sql-hash <query.md>     the certified_sha to record when you certify a query

<kb_root> contains the three top-level folders:
    analytics-reference/   every Markdown file here is a node: frontmatter with id, type, title, owner, status, updated
    execution/             the same, and skills (SKILL.md, Agent Skills format; their [[links]] count as `uses`)
    system/                never scanned

Exempt from the node rule: a folder's README.md, and any file inside a skill's folder beside its SKILL.md.
Other files (SQL, CSV, images) are attachments: a node must mention them or `check` warns.

Edges are frontmatter keys, one per relation (see VERBS), plus a `tables:` list of warehouse tables.
Standard library only. Frontmatter uses a deliberately small YAML subset:
`key: value` scalars and inline lists `key: [a, b, c]`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

# Lower rank = more fundamental. A node may only depend on equal or lower rank.
RANK = {
    "source": 0,
    "register": 0,
    "tooling": 0,
    "entity": 1,
    "query": 2,
    "metric": 3,
    "model": 4,
    "framework": 4,
    "analysis": 5,
    "decision": 6,
}
SCAN_DIRS = ["analytics-reference", "execution"]
COMMON_REQUIRED = ["id", "type", "title", "owner", "status", "updated"]
TYPE_REQUIRED = {
    "source": ["system"],
    "register": ["system"],
    "tooling": ["system"],
    "entity": ["grain", "primary_key"],
    "query": ["warehouse_object"],
    "metric": ["unit", "grain"],
    "model": ["kind"],
    "framework": [],
    "analysis": ["question", "confidence"],
    "decision": ["decided_on", "review_on", "outcome"],
}
# Required once a person has signed the node off. A draft query leaves them empty: only its owner certifies it.
REVIEWED_REQUIRED = {"query": ["certified_by", "certified_on"]}
ENUMS = {
    "status": {"draft", "reviewed", "deprecated"},
    "confidence": {"low", "medium", "high"},
    "outcome": {"pending", "worked", "mixed", "failed", "unclear"},
}

# relation -> {source type: allowed target types}; None allows any pair. A relation is typed only where
# the two node types do not already say what the edge means; every other dependency is `uses`
# (same level or lower) and every association that is not a dependency is `see_also`.
VERBS = {
    "computed_by": {"metric": {"query"}},
    "reads": {"metric": {"source"}, "query": {"source"}},
    "derived_from": {"metric": {"metric"}, "query": {"query"}},
    "cites": {"metric": {"source"}},
    "changes": {"decision": {"metric", "model", "register", "framework", "entity", "query", "source"}},
    "reviews": {"analysis": {"decision"}},
    "uses": None,
    "see_also": None,
}
NON_DEPENDENCY = {"see_also", "reviews", "changes"}
LEGACY_KEYS = ("depends_on", "implementation")
# Each tuple is a set of alternatives: a node of that type needs at least one of them.
REQUIRED_EDGES = {
    "metric": ("computed_by", "tables"),
    "query": ("reads", "tables"),
    "entity": ("uses",),
    "analysis": ("uses",),
    "model": ("uses",),
    "decision": ("changes", "uses"),
}
# depends_on pair -> relation, used by migrate; every other pair is `uses`.
MIGRATE_PAIRS = {
    ("metric", "metric"): "derived_from",
    ("query", "query"): "derived_from",
    ("metric", "source"): "reads",
    ("query", "source"): "reads",
}

WIKI_LINK = re.compile(r"\[\[([a-z]+\.[a-z0-9\-]+)\]\]")
NODE_ID = re.compile(r"^(?:%s|skill)\.[a-z0-9\-]+$" % "|".join(RANK))
SQL_TABLE = re.compile(r"(?:from|join)\s+([a-z0-9_]+\.[a-z0-9_]+)", re.I)
# `from` that does not name a table: extract(year from a.b), substring(x from a.b), x is distinct from a.b
NOT_A_TABLE = re.compile(r"\b(?:extract|substring|trim|overlay)\s*\([^()]*\)|\bdistinct\s+from\s+[a-z0-9_.]+", re.I)
STALE_DRAFT_DAYS = 30
SQL_BLOCK = re.compile(r"```sql\n(.*?)```", re.S)
MIN_MENTION_TITLE = 5


class Finding(namedtuple("Finding", "kind where message")):
    def __str__(self) -> str:
        return f"{self.kind:16s} {self.where}: {self.message}"


class Doc:
    def __init__(self, path: Path, meta: dict, body: str, skill: bool = False):
        self.path = path
        self.meta = meta
        self.body = body
        self.skill = skill

    @property
    def id(self) -> str:
        if self.skill:
            return f"skill.{self.meta.get('name', self.path.parent.name)}"
        return self.meta.get("id", "")

    @property
    def type(self) -> str:
        return "skill" if self.skill else self.meta.get("type", "")

    def list_field(self, key: str) -> list[str]:
        value = self.meta.get(key, [])
        return value if isinstance(value, list) else [value] if value else []

    def wiki_links(self) -> list[str]:
        return sorted(set(WIKI_LINK.findall(self.body)))

    def edges(self, legacy: bool = True) -> list[tuple[str, str]]:
        """(relation, target id) for every edge this node declares. A skill's body links count as `uses`.
        depends_on and implementation (deprecated) read as `uses` unless legacy is False."""
        if self.skill:
            return [("uses", t) for t in self.wiki_links() if t != self.id]
        out = [(v, t) for v in VERBS for t in self.list_field(v)]
        if legacy:
            out += [("uses", t) for t in self.list_field("depends_on")]
            impl = self.meta.get("implementation")
            if impl and NODE_ID.match(str(impl)):
                out.append(("uses", impl))
        return out

    def edge_targets(self) -> set[str]:
        return {t for _, t in self.edges()}


def parse_value(raw: str):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [item.strip() for item in inner.split(",") if item.strip()] if inner else []
    return raw


def parse_file(path: Path, skill: bool = False) -> Doc | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return None  # no frontmatter: not a node
    end = text.find("\n---", 4)
    if end == -1:
        raise ValueError("unterminated frontmatter")
    meta: dict = {}
    for lineno, line in enumerate(text[4:end].splitlines(), start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"line {lineno}: expected 'key: value'")
        key, _, value = line.partition(":")
        meta[key.strip()] = parse_value(value)
    return Doc(path, meta, text[end + 4 :], skill=skill)


def scan(root: Path) -> list[tuple[Path, str, Doc | None, Finding | None]]:
    """Walk the scanned folders once: (path, role, parsed doc, problem). Role is node, skill, readme,
    skill_file or attachment. A Markdown node with no frontmatter has no doc and no problem: check reports it."""
    out = []
    for top in SCAN_DIRS:
        for path in sorted(p for p in (root / top).rglob("*") if p.is_file() and not p.name.startswith(".")):
            folder, in_skill = path.parent, False
            while folder != root and not in_skill:
                in_skill = (folder / "SKILL.md").is_file()
                folder = folder.parent
            if in_skill:
                role = "skill" if path.name == "SKILL.md" else "skill_file"
            elif path.suffix != ".md":
                role = "attachment"
            else:
                role = "readme" if path.name == "README.md" else "node"
            doc = problem = None
            if role in ("node", "skill"):
                where = str(path.relative_to(root))
                try:
                    doc = parse_file(path, skill=role == "skill")
                except ValueError as exc:
                    problem = Finding("not_a_node", where, f"frontmatter does not parse: {exc}")
                if role == "skill" and problem is None and not (doc and doc.meta.get("name") and doc.meta.get("description")):
                    doc, problem = None, Finding("missing_field", where, "skill needs 'name' and 'description' frontmatter")
            out.append((path, role, doc, problem))
    return out


def load(root: Path, entries=None) -> tuple[list[Doc], list[Doc], list[Finding]]:
    """(nodes, skills, problems)."""
    artifacts, skills, errors = [], [], []
    for path, role, doc, problem in entries or scan(root):
        if problem:
            errors.append(problem)
        elif doc:
            (skills if role == "skill" else artifacts).append(doc)
    return artifacts, skills, errors


def sql_hash(body: str) -> str | None:
    """Fingerprint of a query artifact's SQL: the first 12 hex digits of sha256 over its ```sql blocks,
    trailing spaces ignored. Recorded as `certified_sha` when the query is certified, so any later edit
    to the SQL shows up, whether or not someone remembered to bump `updated`."""
    blocks = SQL_BLOCK.findall(body)
    if not blocks:
        return None
    text = "\n".join("\n".join(line.rstrip() for line in b.strip().splitlines()) for b in blocks)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def parse_date(value) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        return None


def sql_tables(body: str) -> list[str]:
    found: list[str] = []
    for block in SQL_BLOCK.findall(body):
        for name in SQL_TABLE.findall(NOT_A_TABLE.sub(" ", block)):
            if name.lower() not in found:
                found.append(name.lower())
    return found


def check(root: Path, today: dt.date) -> tuple[list[Finding], list[Finding], int]:
    entries = scan(root)
    artifacts, skills, errors = load(root, entries)
    warnings: list[Finding] = []
    nodes = artifacts + skills
    by_id: dict[str, Doc] = {}
    rel = lambda d: str(d.path.relative_to(root))  # noqa: E731

    mentioned = "\n".join(d.body for d in nodes)
    for path, role, doc, problem in entries:
        where = str(path.relative_to(root))
        if role == "node" and doc is None and problem is None:
            errors.append(Finding("not_a_node", where,
                                  "plain Markdown: every file here is a node, so it needs frontmatter"))
        elif role == "attachment" and path.name not in mentioned:
            warnings.append(Finding("unlinked_attachment", where,
                                    "no node mentions this file; name it in the node it belongs to"))

    for a in artifacts:
        if a.type not in RANK:
            errors.append(Finding("missing_field", rel(a), f"unknown type '{a.type}' (expected one of {sorted(RANK)})"))
        signed_off = REVIEWED_REQUIRED.get(a.type, []) if a.meta.get("status") != "draft" else []
        for key in COMMON_REQUIRED + TYPE_REQUIRED.get(a.type, []) + signed_off:
            if not a.meta.get(key):
                errors.append(Finding("missing_field", rel(a), f"missing required field '{key}'"))
        if a.id and a.type and not a.id.startswith(f"{a.type}."):
            errors.append(Finding("missing_field", rel(a), f"id '{a.id}' must start with '{a.type}.'"))
        for key, allowed in ENUMS.items():
            if a.meta.get(key) and a.meta[key] not in allowed:
                errors.append(Finding("missing_field", rel(a), f"{key} '{a.meta[key]}' not in {sorted(allowed)}"))
        if a.id in by_id:
            errors.append(Finding("missing_field", rel(a), f"duplicate id '{a.id}' (also in {rel(by_id[a.id])})"))
        elif a.id:
            by_id[a.id] = a
        for key, value in a.meta.items():
            values = value if isinstance(value, list) else [value]
            if key not in VERBS and key not in LEGACY_KEYS and key not in ("id", "tables") \
                    and any(NODE_ID.match(str(v)) for v in values):
                errors.append(Finding("unknown_verb", rel(a),
                                      f"'{key}' holds node ids but is not a relation ({', '.join(VERBS)}, tables)"))
    for sk in skills:
        by_id.setdefault(sk.id, sk)

    inbound: dict[str, int] = {i: 0 for i in by_id}
    # While any node still holds depends_on or implementation the base has not migrated: bare links warn for
    # that release, so an existing base keeps passing. They become errors once the last legacy key is gone.
    unmigrated_base = any(a.meta.get(k) for a in artifacts for k in LEGACY_KEYS)
    declared = {frozenset((a.id, t)) for a in nodes for _, t in a.edges()}  # an edge in either file declares a link
    for a in nodes:
        old = [k for k in LEGACY_KEYS if a.meta.get(k)]
        if old:
            warnings.append(Finding("depends_on", rel(a), f"{' and '.join(old)} will become errors next release: run `kb.py migrate`"))
        for verb, target in a.edges():
            dest = by_id.get(target)
            if not dest:
                errors.append(Finding("broken_edge", rel(a), f"{verb} '{target}' does not exist"))
                continue
            inbound[target] += 1
            allowed = VERBS.get(verb)
            if allowed is not None and not a.skill and dest.type not in allowed.get(a.type, ()):
                where_ok = f"a {a.type} may only target {sorted(allowed[a.type])} with {verb}" if a.type in allowed \
                    else f"{verb} is only for {sorted(allowed)} nodes; use `uses` or `see_also`"
                errors.append(Finding("bad_target", rel(a), f"{a.id} {verb} {target}: {where_ok}"))
            if verb not in NON_DEPENDENCY and a.type in RANK and dest.type in RANK and RANK[dest.type] > RANK[a.type]:
                errors.append(Finding("level", rel(a), f"{a.type} cannot depend on higher-level {dest.type} '{target}'"))
            if dest.meta.get("status") == "deprecated":
                warnings.append(Finding("deprecated_target", rel(a), f"{verb} '{target}', which is deprecated"))
        for link in a.wiki_links():
            if link not in by_id:
                errors.append(Finding("broken_edge", rel(a), f"broken link [[{link}]]"))
            elif link != a.id:
                inbound[link] += 1
                if not a.skill and frozenset((a.id, link)) not in declared:
                    (warnings if unmigrated_base else errors).append(
                        Finding("undeclared_link", rel(a), f"[[{link}]] is linked in the text but no edge declares it"))

    for a in artifacts:
        legacy = any(a.meta.get(k) for k in LEGACY_KEYS)
        have = {v for v, _ in a.edges(legacy=False)} | ({"tables"} if a.meta.get("tables") else set())
        need = REQUIRED_EDGES.get(a.type)
        if need and not legacy and not have & set(need):
            errors.append(Finding("missing_edge", rel(a), f"{a.id} needs {' or '.join(need)}"))
        if a.type == "query" and not legacy:
            declared_tables = {t.lower() for t in a.list_field("tables")}
            for table in sql_tables(a.body):
                if table not in declared_tables:
                    errors.append(Finding("sql_edge_missing", rel(a), f"the SQL reads {table} but 'tables' does not list it"))

    by_title: dict[str, list[str]] = {}
    for a in artifacts:
        title = str(a.meta.get("title") or "")
        if len(title) > MIN_MENTION_TITLE:
            by_title.setdefault(title, []).append(a.id)
    if by_title:
        names = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in sorted(by_title, key=len, reverse=True)) + r")\b")
        for a in artifacts:
            for title in sorted(set(names.findall(a.body))):
                for other in by_title[title]:
                    if other != a.id and frozenset((a.id, other)) not in declared:
                        warnings.append(Finding("unlinked_mention", rel(a), f"names '{title}' but no edge connects them to {other}"))

    reviewed = {t for a in artifacts for v, t in a.edges() if v == "reviews"}
    for a in artifacts:
        if a.meta.get("owner") == "unowned":
            warnings.append(Finding("owner", rel(a), "no owner (owner: unowned)"))
        updated = parse_date(a.meta.get("updated"))
        if a.meta.get("status") == "draft" and updated and (today - updated).days > STALE_DRAFT_DAYS:
            warnings.append(Finding("stale_draft", rel(a), f"draft for {(today - updated).days} days; review or delete it"))
        if a.type == "metric":
            for verb, target in a.edges():
                if verb == "computed_by" and target in by_id and by_id[target].meta.get("status") == "draft":
                    warnings.append(Finding("certification", rel(a), f"computed_by '{target}', which is a draft: "
                                                                     "not certified yet"))
        if a.type == "query" and (a.meta.get("status") != "draft" or a.meta.get("certified_by")):
            certified = parse_date(a.meta.get("certified_on"))
            if certified and updated and updated > certified:
                warnings.append(Finding("certification", rel(a), f"changed after certification ({certified}); re-certify"))
            current, recorded = sql_hash(a.body), a.meta.get("certified_sha")
            if current is None:
                warnings.append(Finding("certification", rel(a), "certified query has no ```sql block"))
            elif not recorded:
                warnings.append(Finding("certification", rel(a), f"no certified_sha; record `certified_sha: {current}` when you certify it"))
            elif recorded != current:
                warnings.append(Finding("certification", rel(a), f"SQL changed since certification (certified_sha {recorded}, "
                                                                 f"now {current}); re-certify"))
        if a.type == "decision":
            review_on = parse_date(a.meta.get("review_on"))
            outcome = a.meta.get("outcome")
            if outcome == "pending" and review_on and review_on < today:
                warnings.append(Finding("review_overdue", rel(a), f"review overdue since {review_on}; close the loop"))
            if outcome and outcome != "pending" and a.id not in reviewed:
                warnings.append(Finding("review_missing", rel(a), f"outcome '{outcome}' has no review analysis (reviews: {a.id})"))
        elif a.id in inbound and inbound[a.id] == 0:
            warnings.append(Finding("orphan", rel(a), "nothing links to this node"))

    return errors, warnings, len(nodes)


def build_index(root: Path) -> dict:
    artifacts, skills, errors = load(root)
    if errors:
        raise SystemExit("cannot index, parse errors:\n  " + "\n  ".join(map(str, errors)))
    nodes, edges = [], []
    for a in artifacts + skills:
        meta = {k: v for k, v in a.meta.items() if k not in ("id", "type") and k not in VERBS and k not in LEGACY_KEYS}
        nodes.append({"id": a.id, "type": a.type, **meta, "path": str(a.path.relative_to(root))})
        seen: set[tuple[str, str]] = set()
        for verb, target in a.edges():
            if (verb, target) not in seen and target != a.id:
                seen.add((verb, target))
                edges.append({"from": a.id, "verb": verb, "to": target})
    return {"generated": dt.date.today().isoformat(), "nodes": nodes, "edges": edges}


def migrate(root: Path) -> tuple[list[str], list[str]]:
    """Rewrite depends_on and implementation as typed edges, by the node types they join.
    Returns (files changed, body links that no edge covers: a person types those)."""
    artifacts, skills, _ = load(root)
    by_id = {d.id: d for d in artifacts + skills}
    changed: list[str] = []
    for a in artifacts:
        wants_tables = a.type == "query" and not a.meta.get("tables") and sql_tables(a.body)
        if not (any(k in a.meta for k in LEGACY_KEYS) or wants_tables):
            continue
        new: dict[str, list[str]] = {}
        for dep in a.list_field("depends_on"):
            target = by_id.get(dep)
            if dep == a.meta.get("implementation"):
                continue  # becomes computed_by below
            builds_impl = a.type == "metric" and target and target.type == "query" \
                and target.meta.get("warehouse_object") == a.meta.get("implementation")
            verb = "computed_by" if builds_impl else MIGRATE_PAIRS.get((a.type, target.type), "uses") if target else "uses"
            new.setdefault(verb, []).append(dep)
        impl = a.meta.get("implementation")
        if impl:
            if NODE_ID.match(str(impl)):
                new.setdefault("computed_by", []).append(impl)
            else:
                new.setdefault("tables", []).append(str(impl))
        if a.type == "query" and not a.meta.get("tables"):
            new.setdefault("tables", []).extend(sql_tables(a.body))
        text = a.path.read_text(encoding="utf-8")
        head, _, body = text[4:].partition("\n---")
        head, sep = "---\n" + head, "\n---"
        lines, at = [], None
        for line in head.split("\n"):
            key = line.partition(":")[0].strip()
            if key in LEGACY_KEYS:
                at = len(lines) if at is None else at
                continue
            lines.append(line)
        order = [*VERBS, "tables"]
        for verb in order:
            if verb not in new:
                continue
            present = [i for i, l in enumerate(lines) if l.partition(":")[0].strip() == verb]
            merged = list(dict.fromkeys(a.list_field(verb) + new[verb]))
            line = f"{verb}: [{', '.join(merged)}]"
            if present:
                lines[present[0]] = line
            else:
                lines.insert(at if at is not None else len(lines), line)
                at = (at if at is not None else len(lines) - 1) + 1
        a.path.write_text("\n".join(lines) + sep + body, encoding="utf-8")
        changed.append(str(a.path.relative_to(root)))
    artifacts, skills, _ = load(root)
    by_id = {d.id: d for d in artifacts + skills}
    untyped = []
    for a in artifacts:
        for link in a.wiki_links():
            if link in by_id and link != a.id and link not in a.edge_targets() and a.id not in by_id[link].edge_targets():
                untyped.append(f"{a.path.relative_to(root)}: [[{link}]]")
    return changed, untyped


def first_sentence(text: str) -> str:
    """A skill description's first sentence, for the index table."""
    head = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip(), maxsplit=1)[0]  # not at "e.g. the"
    return head.replace("|", "\\|")


def render_markdown(index: dict) -> str:
    lines = [
        "# Knowledge base index",
        "",
        f"_Generated by `tools/kb.py index` on {index['generated']}. Do not edit by hand._",
        "",
    ]
    order = sorted(RANK, key=lambda t: (RANK[t], t)) + ["skill"]
    for t in order:
        nodes = [n for n in index["nodes"] if n["type"] == t]
        if not nodes:
            continue
        if t == "skill":  # skills have a name and a description, not a title, owner, or status
            lines += [f"## Skill ({len(nodes)})", "", "| id | what it does |", "|---|---|"]
            for n in sorted(nodes, key=lambda n: n["id"]):
                lines.append(f"| [`{n['id']}`]({n['path']}) | {first_sentence(n.get('description', ''))} |")
            lines.append("")
            continue
        lines += [f"## {t.capitalize()} ({len(nodes)})", "", "| id | title | owner | status |", "|---|---|---|---|"]
        for n in sorted(nodes, key=lambda n: n["id"]):
            lines.append(f"| [`{n['id']}`]({n['path']}) | {n.get('title', '')} | {n.get('owner', '')} | {n.get('status', '')} |")
        lines.append("")
    pending = [n for n in index["nodes"] if n["type"] == "decision" and n.get("outcome") == "pending"]
    if pending:
        lines += ["## Decisions awaiting review", ""]
        for n in sorted(pending, key=lambda n: n.get("review_on", "")):
            lines.append(f"- **{n.get('review_on')}**: [`{n['id']}`]({n['path']}) {n.get('title', '')}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_check = sub.add_parser("check", help="validate a knowledge base")
    p_check.add_argument("kb_root", type=Path)
    p_check.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    p_index = sub.add_parser("index", help="write index.json and INDEX.md into <kb_root>")
    p_index.add_argument("kb_root", type=Path)
    p_migrate = sub.add_parser("migrate", help="rewrite depends_on and implementation as typed edges")
    p_migrate.add_argument("kb_root", type=Path)
    p_hash = sub.add_parser("sql-hash", help="print the certified_sha for a query artifact")
    p_hash.add_argument("file", type=Path)
    args = parser.parse_args()

    if args.command == "sql-hash":
        doc = parse_file(args.file)
        h = sql_hash(doc.body) if doc else None
        if not h:
            print(f"{args.file}: no ```sql block", file=sys.stderr)
            return 2
        print(h)
        return 0

    if not (args.kb_root / "analytics-reference").is_dir():
        print(f"no analytics-reference/ folder in {args.kb_root}", file=sys.stderr)
        return 2

    if args.command == "check":
        errors, warnings, n = check(args.kb_root, args.today)
        for e in errors:
            print(f"error    {e}")
        for w in warnings:
            print(f"warning  {w}")
        print(f"\n{n} nodes and skills · {len(errors)} errors · {len(warnings)} warnings")
        return 1 if errors else 0

    if args.command == "migrate":
        changed, untyped = migrate(args.kb_root)
        for f in changed:
            print(f"rewrote  {f}")
        for u in untyped:
            print(f"untyped  {u}  (add see_also, uses or another relation to that file's frontmatter)")
        print(f"\n{len(changed)} files rewritten · {len(untyped)} links left for a person to type")
        return 0

    index = build_index(args.kb_root)
    (args.kb_root / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    (args.kb_root / "INDEX.md").write_text(render_markdown(index), encoding="utf-8")
    print(f"wrote index.json and INDEX.md ({len(index['nodes'])} nodes, {len(index['edges'])} edges)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
