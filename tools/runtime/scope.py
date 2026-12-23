"""Scope an agent check to what changed, once a knowledge base is too big to read in one prompt.

A base under FULL_READ_TOKENS keeps today's full read. A larger one is cut into groups. A group is
the pages changed since the commit recorded in system/state/last-run.json, plus the context a check
needs to judge them, in prompt text of at most GROUP_TOKENS (the agent reads nothing else):

  1. for semantic integrity, the typed dependents: pages whose `uses`, `computed_by`, `reads`,
     `derived_from` or `cites` edge points at a changed page (a changed definition breaks them first);
  2. pages that link to or from a changed page, in either direction;
  3. the pages that best match each changed passage anywhere in the base (BM25), so a paraphrased
     copy that nothing links to still lands beside the passage it repeats.

Groups are not chunks of the base: each holds whole pages with the context of the pages it covers,
and the model-free scans (tools/checks/*.py) still read the whole base on every run.
"""
from __future__ import annotations

import math
import re
import subprocess
from collections import Counter
from pathlib import Path

import kb

FULL_READ_TOKENS = 100_000
GROUP_TOKENS = 50_000
MATCHES = 10  # BM25 hits per changed passage; more finds more loosely reworded copies, and costs more to read
CHARS_PER_TOKEN = 4
DEPENDENCY_EDGES = set(kb.VERBS) - kb.NON_DEPENDENCY
WORD = re.compile(r"[a-z0-9]{3,}")


def tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout


def changed_passages(root: Path, since: str) -> dict[str, list[str]]:
    """{page path relative to root: added passages} for every page changed since commit `since`.
    An untracked page counts whole."""
    out: dict[str, list[str]] = {}
    scan = [d for d in kb.SCAN_DIRS if (root / d).exists()]
    diff = _git(root, "diff", "--unified=0", "--relative", since, "--", *scan)
    page, hunk = None, []
    for line in diff.splitlines() + ["diff --git"]:
        if line.startswith(("diff --git", "@@")):
            if page and hunk:
                out.setdefault(page, []).append("\n".join(hunk))
            hunk = []
            if line.startswith("diff --git"):
                page = None
        elif line.startswith("+++ b/") and line.endswith(".md"):
            page = line[6:]
        elif line.startswith("+") and not line.startswith("+++") and page:
            hunk.append(line[1:])
    for path in _git(root, "ls-files", "--others", "--exclude-standard", "--", *scan).split("\n"):
        if path.endswith(".md"):
            out[path] = [(root / path).read_text(encoding="utf-8")]
    return {p: [t for t in ts if t.strip()] for p, ts in out.items() if (root / p).exists()}


class Bm25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(WORD.findall(t.lower())) for t in texts]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(len(texts), 1)
        df = Counter(w for c in self.tf for w in c)
        n = len(texts)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}

    def rank(self, query: str) -> list[int]:
        words = set(WORD.findall(query.lower())) & self.idf.keys()
        scores = []
        for i, tf in enumerate(self.tf):
            norm = self.k1 * (1 - self.b + self.b * self.len[i] / self.avg)
            scores.append(sum(self.idf[w] * tf[w] * (self.k1 + 1) / (tf[w] + norm) for w in words if w in tf))
        return [i for i in sorted(range(len(scores)), key=lambda i: -scores[i]) if scores[i] > 0]


def plan(root: Path, since: str, check: str, group_tokens: int = GROUP_TOKENS, matches: int = MATCHES) -> list[dict]:
    """One entry per group: {"changed": [paths], "context": [paths]}, every path relative to root.
    A changed page always stays; context is dropped from the end of its priority order to fit."""
    artifacts, skills, _ = kb.load(root)
    docs = artifacts + skills
    path_of = {d.id: str(d.path.relative_to(root)) for d in docs}
    text = {str(d.path.relative_to(root)): d.path.read_text(encoding="utf-8") for d in docs}
    size = {p: tokens(_block(root, p)) for p in text}
    edges = {d.id: d.edges() for d in docs}
    index = Bm25([text[path_of[d.id]] for d in docs])
    by_path = {path_of[d.id]: d for d in docs}

    units = []
    for page, passages in sorted(changed_passages(root, since).items()):
        if page not in by_path:
            continue
        me = by_path[page].id
        linked = [t for _, t in edges[me]] + [i for i, es in edges.items() if any(t == me for _, t in es)]
        dependents = [i for i, es in edges.items() if any(r in DEPENDENCY_EDGES and t == me for r, t in es)]
        order = (dependents if check == "semantic-integrity" else []) + linked
        found = []
        for passage in passages:
            found += [docs[i].id for i in index.rank(passage)[:matches]]
        context = []
        for doc_id in order + found:
            p = path_of.get(doc_id)
            if p and p != page and p not in context:
                context.append(p)
        units.append({"changed": [page], "context": context})

    groups: list[dict] = []
    for unit in units:
        for g in groups:
            merged = list(dict.fromkeys(g["changed"] + unit["changed"] + g["context"] + unit["context"]))
            if sum(size[p] for p in merged) <= group_tokens:
                g["changed"] += unit["changed"]
                g["context"] = [p for p in merged if p not in g["changed"]]
                break
        else:
            groups.append(dict(unit))
    for g in groups:
        used = sum(size[p] for p in g["changed"])
        keep = []
        for p in g["context"]:
            if used + size[p] <= group_tokens:
                keep.append(p)
                used += size[p]
        g["context"] = keep
    return groups


def _block(root: Path, p: str) -> str:
    return f"### {p}\n\n```markdown\n{(root / p).read_text(encoding='utf-8').rstrip()}\n```\n"


def render(root: Path, group: dict) -> str:
    """The pages of one group as prompt text."""
    block = lambda p: _block(root, p)
    return ("## Pages changed since the last run (report on these)\n\n" + "\n".join(map(block, group["changed"]))
            + "\n## Context (unchanged; read to judge the changed pages, report on them only through a changed page)\n\n"
            + "\n".join(map(block, group["context"])))


def base_tokens(root: Path) -> int:
    artifacts, skills, _ = kb.load(root)
    return sum(tokens(d.path.read_text(encoding="utf-8")) for d in artifacts + skills)
