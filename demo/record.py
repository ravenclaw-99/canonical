#!/usr/bin/env python3
"""Record the side-by-side demo: the same question, asked with and without the knowledge base.

    python3 demo/record.py                     every question, both sides
    python3 demo/record.py nrr --side without  one question, one side
    python3 demo/record.py --condense          add a short version of each saved answer

Each run starts Claude Code headless (`claude -p`) in a fresh, empty temporary folder:

    without   query.py only: the same read-only warehouse, and nothing else
    with      query.py plus a copy of examples/lumen (the knowledge base), with a CLAUDE.md that
              points at AGENTS.md, which is how a team would wire it up

The model, prompt, tools, and data are identical. The only tools allowed are reading files and
running query.py. No web, no MCP servers, no writes. Transcripts are saved to demo/transcripts/ as
compact JSON (each step with its time offset) for the site's replay. Raw event streams go to
demo/.runs/ (ignored by Git); `--from-raw` rebuilds the transcripts from them.

Needs the `claude` CLI, signed in. Each run uses your account's model usage.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
KB = ROOT / "examples" / "lumen"
WAREHOUSE = HERE / "warehouse"
OUT = HERE / "transcripts"
RAW = HERE / ".runs"

ALLOWED = ["Bash(python3 query.py:*)", "Read", "Glob", "Grep", "Bash(ls:*)"]
DISALLOWED = ["Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch", "Task", "Agent"]


def certified_sql(name: str) -> str:
    text = (KB / f"analytics-reference/data/certified-queries/{name}.md").read_text()
    return text.split("```sql\n")[1].split("```")[0]


def answer_key() -> dict:
    """The right answers, from the certified definitions and the generator's ground truth."""
    sys.path.insert(0, str(WAREHOUSE))
    import query  # noqa: E402

    db = query.connect()
    fix = lambda sql: query.BARE_PART.sub(lambda m: f"{m.group(1)}('{m.group(2)}',", sql)  # noqa: E731
    nrr = {r[0]: r[1] for r in db.execute(fix(certified_sql("fct-nrr-monthly")))}
    v2 = dict(db.execute("select month, nrr from analytics.fct_nrr_monthly_v2"))
    arr = db.execute(f"select sum(arr_usd) from ({fix(certified_sql('fct-arr-daily'))}) where snapshot_date = '2026-10-31'").fetchone()[0]
    table_arr = db.execute("select sum(arr_usd) from analytics.fct_arr_daily where snapshot_date = '2026-10-31'").fetchone()[0]
    plan = dict(db.execute("""select line, amount_usd from raw_pigment.plan_lines
                              where version_name = 'Latest' and month = '2026-10-01'"""))
    like_for_like = plan["ARR"] - 12 * plan["Implementation fees"]
    facts = json.loads((WAREHOUSE / "build" / "facts.json").read_text())
    return {
        "finance": {
            "certified_arr_oct": round(arr), "table_arr_oct": round(table_arr), "plan_arr_line": plan["ARR"],
            "plan_impl_fees": plan["Implementation fees"], "plan_like_for_like": like_for_like,
            "vs_plan_like_for_like": round(arr - like_for_like), "vs_plan_raw_table": round(table_arr - plan["ARR"]),
            "certified_nrr_oct": round(nrr["2026-10-31"], 4), "certified_nrr_sep": round(nrr["2026-09-30"], 4),
            "warehouse_nrr_oct": v2["2026-10-31"]},
        "ops": facts["ops"],
        "product": facts["product"],
        "tax": {k: v for k, v in facts["tax"].items() if k != "register"},
    }


def workspace(side: str) -> Path:
    ws = Path(tempfile.mkdtemp(prefix=f"lumen-{side}-"))
    if side == "with":
        shutil.copytree(KB, ws, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        (ws / "CLAUDE.md").write_text("Lumen's analytics knowledge base. Read and follow @AGENTS.md before you start.\n")
    shutil.copy(WAREHOUSE / "query.py", ws / "query.py")
    return ws


def short(text: str, lines: int = 14, width: int = 160) -> str:
    out = [ln[:width] for ln in text.strip("\n").splitlines()[:lines]]
    more = len(text.strip("\n").splitlines()) - lines
    if more > 0:
        out.append(f"… {more} more lines")
    return "\n".join(out)


QUERY = re.compile(r"""python3 query\.py\s+(?:"((?:[^"\\]|\\.)*)"|'([^']*)')""", re.S)


HEREDOC = re.compile(r"cat\s*>\s*(\S+)\s*<<\s*'?(\w+)'?\n(.*?)\n\2", re.S)
TEMP_PATH = re.compile(r"/(?:private/)?(?:tmp|var/folders)/[^\s`'\")\]]*")
LOCAL_USER = re.compile(r"\b" + re.escape(getpass.getuser()) + r"\b")


def scrub(text: str) -> str:
    """Keep the recorder's machine out of published transcripts: scratch paths and the local username (ls -l shows it)."""
    return LOCAL_USER.sub("analyst", TEMP_PATH.sub("<scratch file>", text))


def files_in(part: str) -> list[str]:
    return [w for w in shlex_split(part)[1:] if not w.startswith("-") and ("/" in w or "." in w) and not w.isdigit()]


def shlex_split(cmd: str) -> list[str]:
    try:
        return shlex.split(cmd)
    except ValueError:
        return cmd.split()


def bash_step(cmd: str) -> dict:
    """Label a shell command the way a person would describe it: read files, query, search, list."""
    saved = {m.group(1): m.group(3) for m in HEREDOC.finditer(cmd)}
    # A shell shortcut such as  Q(){ python3 query.py "$1"; }  followed by  Q "select ..."
    args = QUERY.findall(cmd)
    for fn in re.findall(r"(\w+)\s*\(\)\s*\{\s*python3 query\.py\s+\"\$[1@]\"", cmd):
        args += re.findall(r"(?<![\w.])" + re.escape(fn) + r"""\s+(?:"((?:[^"\\]|\\.)*)"|'([^']*)')""", cmd, flags=re.S)
    sqls = []
    for a, b in args:
        sql = (a or b).replace('\\"', '"').strip()
        if sql in ("$1", "$@"):
            continue
        m = re.fullmatch(r"\$\(cat\s+(\S+)\)", sql)
        if m:
            sql = saved.get(m.group(1), "-- (SQL saved to a file earlier in the run)")
        sqls.append(sql.strip())
    if sqls:
        return {"kind": "sql", "label": "Query the warehouse", "detail": "\n\n".join(sqls)}
    if HEREDOC.search(cmd):
        return {"kind": "note", "text": "Saves a query to a scratch file"}
    if "query.py" in cmd and "--tables" in cmd:
        return {"kind": "list", "label": "List warehouse tables"}
    parts = [x.strip() for x in re.split(r";|&&|\|\||\|", cmd) if x.strip()]
    parts = [x for x in parts if not x.startswith(("cd ", "echo", "head", "tail", "wc", "sort", "2>"))] or parts
    verbs = {x.split()[0] for x in parts}
    if verbs & {"cat", "sed", "less", "more"}:
        files = [f for x in parts if x.split()[0] in ("cat", "sed") for f in files_in(x)]
        names = ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")
        return {"kind": "read", "label": names or "files"}
    if verbs & {"grep", "rg"}:
        return {"kind": "search", "label": "Search the knowledge base"}
    if verbs & {"ls", "find", "tree"}:
        return {"kind": "list", "label": "List files"}
    return {"kind": "shell", "label": cmd[:120]}


def step_for(tool: dict, ws: str) -> dict:
    name, inp = tool["name"], tool.get("input", {})
    strip = lambda s: re.sub(r"(/private)?" + re.escape(ws.removeprefix("/private")) + r"/?", "", str(s))  # noqa: E731
    if name == "Bash":
        st = bash_step(strip(inp.get("command", "")))
        if st.get("label"):
            st["label"] = scrub(st["label"])
        return st
    if name == "Read":
        return {"kind": "read", "label": strip(inp.get("file_path", ""))}
    if name in ("Glob", "Grep"):
        return {"kind": "search", "label": "Search the knowledge base" if name == "Grep" else f"Find {inp.get('pattern', '')}"}
    return {"kind": "other", "label": name}


def parse(events: list[tuple[float, str]]) -> tuple[list, str, dict]:
    """Turn a stream-json event list into compact replay steps, the final answer, and run stats."""
    steps, pending, final, meta, ws = [], {}, "", {}, ""
    for t, line in events:
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            ws, meta["model"] = ev.get("cwd", ""), ev.get("model")
        elif ev.get("type") == "assistant":
            for block in ev["message"].get("content", []):
                if block.get("type") == "text" and block["text"].strip():
                    steps.append({"t": t, "kind": "note", "text": scrub(block["text"].strip())})
                elif block.get("type") == "tool_use":
                    st = {"t": t, **step_for(block, ws)}
                    pending[block["id"]] = st
                    steps.append(st)
        elif ev.get("type") == "user":
            content = ev.get("message", {}).get("content", [])
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_result" and block.get("tool_use_id") in pending:
                    c = block.get("content")
                    text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
                    st = pending.pop(block["tool_use_id"])
                    st["done"] = t
                    if st["kind"] in ("sql", "list", "shell"):
                        st["result"] = scrub(short(text))
                    if block.get("is_error"):
                        st["error"] = True
        elif ev.get("type") == "result":
            final = scrub((ev.get("result") or "").strip())
            meta.update(duration_s=round(ev.get("duration_ms", 0) / 1000, 1), turns=ev.get("num_turns"),
                        cost_usd=round(ev.get("total_cost_usd") or 0, 2), is_error=ev.get("is_error", False))
    if steps and steps[-1]["kind"] == "note" and steps[-1]["text"] == final:
        steps.pop()  # the last note is the answer itself
    return steps, final, meta


def save(q: dict, side: str, events: list, key: dict, recorded_on: str) -> Path:
    steps, final, meta = parse(events)
    if not final or meta.get("is_error"):
        raise SystemExit(f"{q['id']}/{side}: the run failed, nothing saved.\n{final[-2000:]}")
    OUT.mkdir(exist_ok=True)
    out = OUT / f"{q['id']}.{side}.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    short_version = {k: old[k] for k in ("answer_short", "condensed") if k in old} if old.get("answer") == final else {}
    out.write_text(json.dumps({
        "question_id": q["id"], "side": side, "asker": q["asker"], "question": q["question"], "recorded_on": recorded_on,
        "knowledge_base": side == "with", **meta, "answer_key": key.get(q["id"]), "steps": steps, "answer": final,
        **short_version,
    }, indent=2, ensure_ascii=False) + "\n")
    return out


CONDENSE = """Below is an answer an analyst gave to {asker}, who asked: "{question}"

Rewrite it as the short version {asker} reads first: at most 3 bullet points and 55 words in all.
Keep the analyst's conclusions and numbers exactly as they stated them, even if you think they are
wrong. Don't add, correct, soften or hedge anything. Start each bullet with its key number or
conclusion in bold. Reply with only the bullets.

---
{answer}"""


def condense(path: Path, model: str) -> Path:
    """Add the short version of a recorded answer, written by the same model from its full answer alone.

    The model sees only the answer text: no tools, no warehouse, no knowledge base. It can shorten the
    answer but has nothing to correct it with. The full answer stays in the transcript."""
    run = json.loads(path.read_text())
    prompt = CONDENSE.format(asker=run["asker"], question=run["question"], answer=run["answer"])
    with tempfile.TemporaryDirectory() as ws:
        res = subprocess.run(["claude", "-p", prompt, "--model", model, "--output-format", "json",
                              "--no-session-persistence", "--max-turns", "1", "--setting-sources", "project",
                              "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}', "--tools", ""],
                             cwd=ws, capture_output=True, text=True)
    out = json.loads(res.stdout or "{}")
    if res.returncode != 0 or out.get("is_error") or not out.get("result"):
        raise SystemExit(f"{path.name}: condensing failed\n{(res.stderr or res.stdout)[-2000:]}")
    run["answer_short"] = scrub(out["result"].strip())
    run["condensed"] = {"model": model, "by": "the same model, from the full answer alone (no tools or data)"}
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n")
    return path


def record(q: dict, side: str, prompt_t: str, model: str, key: dict) -> Path:
    ws = workspace(side)
    prompt = prompt_t.replace("{asker}", q["asker"]).replace("{question}", q["question"])
    env = dict(os.environ, LUMEN_WAREHOUSE=str(WAREHOUSE / "build"))
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose",
           "--no-session-persistence", "--max-turns", "60", "--setting-sources", "project",
           "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}',
           "--tools", "Bash", "Read", "Glob", "Grep",
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED]
    RAW.mkdir(exist_ok=True)
    events = []
    t0 = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=ws, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    with (RAW / f"{q['id']}.{side}.jsonl").open("w") as raw:
        for line in proc.stdout:
            t = round(time.monotonic() - t0, 1)
            events.append((t, line.strip()))
            raw.write(json.dumps({"t": t, "event": line.strip()}) + "\n")
            raw.flush()
    proc.wait()
    shutil.rmtree(ws, ignore_errors=True)
    if proc.returncode != 0 and not events:
        raise SystemExit(f"{q['id']}/{side}: claude exited {proc.returncode}\n{proc.stderr.read()[-2000:]}")
    return save(q, side, events, key, dt.date.today().isoformat())


def from_raw(q: dict, side: str, key: dict) -> Path:
    """Rebuild a transcript from its saved event stream, without running anything."""
    p = RAW / f"{q['id']}.{side}.jsonl"
    events = [(e["t"], e["event"]) for e in map(json.loads, p.read_text().splitlines())]
    day = dt.date.fromtimestamp(p.stat().st_mtime).isoformat()
    return save(q, side, events, key, day)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("questions", nargs="*", help="question ids (default: all)")
    ap.add_argument("--side", choices=["with", "without", "both"], default="both")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--from-raw", action="store_true", help="rebuild transcripts from demo/.runs/ without re-running")
    ap.add_argument("--condense", action="store_true", help="add a short version of each saved answer (the full one is kept)")
    a = ap.parse_args()
    if a.condense:
        cfg = json.loads((HERE / "questions.json").read_text())
        ids = [q["id"] for q in cfg["questions"] if not a.questions or q["id"] in a.questions]
        sides = ["without", "with"] if a.side == "both" else [a.side]
        paths = [OUT / f"{i}.{s}.json" for i in ids for s in sides]
        with ThreadPoolExecutor(max_workers=len(paths)) as pool:
            for p in pool.map(lambda p: condense(p, a.model), paths):
                print(f"{p.relative_to(ROOT)}: added the short answer")
        return 0
    if not (WAREHOUSE / "build" / "analytics.db").exists():
        subprocess.run([sys.executable, str(WAREHOUSE / "build.py")], check=True)
    cfg = json.loads((HERE / "questions.json").read_text())
    qs = [q for q in cfg["questions"] if not a.questions or q["id"] in a.questions]
    sides = ["without", "with"] if a.side == "both" else [a.side]
    key = answer_key()
    jobs = [(q, s) for q in qs for s in sides]
    if a.from_raw:
        for q, s in jobs:
            print(f"{q['id']}/{s}: wrote {from_raw(q, s, key).relative_to(ROOT)}")
        return 0
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {pool.submit(record, q, s, cfg["prompt"], a.model, key): (q["id"], s) for q, s in jobs}
        for f, (qid, s) in futures.items():
            print(f"{qid}/{s}: wrote {f.result().relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
