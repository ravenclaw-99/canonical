#!/usr/bin/env python3
"""Canonical runtime: deliver reports, record reviews, and track the autonomy ladder.

Usage (run from anywhere; <kb> is the knowledge-base root, e.g. examples/lumen):

  Delivery
    cli.py notify   <kb> [--check C ...] [--to stdout|slack] [--send]
                    One summary per check. Prints unless --send AND CANONICAL_SLACK_WEBHOOK_URL is set.

  Review (what the review-kb-checks skill calls)
    cli.py findings <kb> [--check C] [--all] [--json]   open findings with their reference codes
    cli.py show     <kb> <REF> [--json]                 one finding in full, with its history
    cli.py record   <kb> <REF> accept|reject|refine --by NAME
                    [--reason TEXT] [--refinement TEXT] [--pr URL] [--minutes N] [--source human|auto]

  Learning loop
    cli.py stats    <kb> [--json]          agreement between recommendation and human, per check and kind
    cli.py autonomy <kb> [--write]         autonomy level per kind; which open findings would auto-accept
    cli.py learn    <kb>                   write calibration.json and review-lessons.md from the ledger

  Agent passes (what system/jobs/run.sh and pipeline.sh call; the agent prints, the runtime writes)
    cli.py check-prompt    <kb> <check>    print a check's full agent prompt (shared rules + check + lessons)
    cli.py check-prompts   <kb> <check> <dir>
                    write the prompts, one file per call: a full read, or for a base over ~100k tokens the
                    pages changed since the last run in groups of 50k tokens or less (scope.py)
    cli.py ingest-findings <kb> <check> [--merge] [reply files]
                    read the check agent's reply on stdin, or each parallel call's reply file, and write the
                    report. --merge keeps today's deterministic findings (checks 2-3); without it the agent's
                    findings are the report (4-5)
    cli.py reviewer-prompt <kb> <check>    print the reviewer agent's full prompt (Level 1)
    cli.py ingest-review   <kb> <check>    read the reviewer agent's reply on stdin; save <check>.review.json

  Proposing fixes as a pull request (system/jobs/propose.sh; opt-in)
    cli.py fix-prompt      <kb> <check>    print the fix agent's prompt: open findings it may apply as written
    cli.py ingest-fixes    <kb> <check>    read the fix agent's reply on stdin; save <check>.fixes.json
    cli.py proposal-check  <kb>            refuse a change set that certifies, marks reviewed, or leaves the KB
    cli.py pr-body         <kb> <check>    the pull request description, with every code and how to review

Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "checks"))

import autonomy  # noqa: E402
import delivery  # noqa: E402
import ledger  # noqa: E402
from common import DEFAULT_ACTION, Finding, write_report  # noqa: E402
import scope  # noqa: E402


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


# --- Delivery -------------------------------------------------------------------------------

def cmd_notify(a) -> int:
    to = a.to or os.environ.get("CANONICAL_DELIVERY", "stdout")
    return delivery.deliver(a.kb, a.check or ledger.CHECKS, to=to, send=a.send, pr_url=a.pr or "",
                            note=a.note or "")


# --- Review ---------------------------------------------------------------------------------

def _open_findings(root: Path, check: str | None, include_all: bool) -> list[dict]:
    latest = ledger.latest_by_ref(ledger.read_ledger(root))
    rows = {r["key"]: r for r in autonomy.levels(root)}
    out = []
    for c, report in ledger.all_reports(root).items():
        if check and c != check:
            continue
        reviews = ledger.load_review(root, c)
        for f in report.get("findings", []):
            status = ledger.status_of(latest.get(f["id"]))
            if status != "open" and not include_all:
                continue
            ok, why = autonomy.auto_accept_gate(f, rows.get(autonomy.key(c, f["kind"])), reviews.get(f["id"]))
            out.append({**f, "check": c, "status": status, "reviewer_agent": reviews.get(f["id"]),
                        "auto_accept": ok, "auto_accept_why": why})
    return out


def cmd_findings(a) -> int:
    items = _open_findings(a.kb, a.check, a.all)
    if a.json:
        print(json.dumps(items, indent=2, ensure_ascii=False))
        return 0
    if not items:
        print("Nothing awaiting review. 🎉")
        return 0
    auto = [f for f in items if f["auto_accept"]]
    if auto:
        print(f"Auto-accepted (Level 2): {len(auto)}. Apply these without discussion unless the owner objects.")
        for f in auto:
            print(f"  {f['id']}  [{f['severity']}] {f['message']}")
        print()
    print(f"{'REF':<11} {'SEV':<7} {'REC':<14} {'STATUS':<9} MESSAGE")
    for f in items:
        if f["auto_accept"]:
            continue
        rec = f"{f['recommended_action']}/{f['confidence'][0]}"
        if f["reviewer_agent"]:
            rec += f" ra:{f['reviewer_agent']['action'][:3]}"
        print(f"{f['id']:<11} {f['severity']:<7} {rec:<14} {f['status']:<9} {delivery._short(f['message'], 90)}")
    print("\nrec = recommended action / confidence (h, m, l); ra = reviewer agent's opinion")
    return 0


def cmd_show(a) -> int:
    hit = ledger.find(a.kb, a.ref)
    if not hit:
        raise SystemExit(f"{a.ref}: not in the current reports. Run `findings --all` to list codes.")
    check, f = hit
    history = [e for e in ledger.read_ledger(a.kb) if e["ref"] == f["id"]]
    review = ledger.load_review(a.kb, check).get(f["id"])
    rows = {r["key"]: r for r in autonomy.levels(a.kb)}
    row = rows.get(autonomy.key(check, f["kind"]))
    ok, why = autonomy.auto_accept_gate(f, row, review)
    if a.json:
        print(json.dumps({**f, "check": check, "reviewer_agent": review, "history": history,
                          "autonomy": row and {k: row[k] for k in ("level", "votes", "agreement", "note")},
                          "auto_accept": ok, "auto_accept_why": why}, indent=2, ensure_ascii=False, default=str))
        return 0
    print(f"{f['id']}  ·  {check}  ·  {f['kind']}  ·  {f['severity']} severity")
    print(f"\n{f['message']}\n")
    print(f"Where:         {f['where']}")
    print(f"Proposed fix:  {f.get('proposed_fix') or '(none)'}")
    basis = f.get("basis", "")
    print(f"Recommended:   {f['recommended_action']} ({f['confidence']} confidence"
          f"{'; ' + basis if basis.startswith('calibrated') else ''})")
    if review:
        print(f"Reviewer agent: {review['action']} ({review.get('confidence', '?')}): {review.get('reason', '')}")
    for e in f.get("evidence", []):
        print(f"  evidence: {e}")
    if row:
        print(f"\nThis kind: level {row['level']} ({autonomy.LEVEL_NAMES[row['level']]}), "
              f"{row['votes']} votes, {pct(row['agreement'])} agreement. {row['note']}")
    print(f"Auto-accept:   {'yes' if ok else 'no'} ({why})")
    print(f"Status:        {ledger.status_of(history[-1] if history else None)}")
    for e in history:
        extra = e.get("refinement") or e.get("reason") or ""
        print(f"  {e['ts']}  {e['human_action']:<7} by {e.get('decided_by', '?')} ({e.get('source', 'human')})"
              f"{': ' + extra if extra else ''}{'  ' + e['pr'] if e.get('pr') else ''}")
    return 0


def cmd_record(a) -> int:
    hit = ledger.find(a.kb, a.ref)
    if not hit:
        raise SystemExit(f"{a.ref}: not in the current reports. Run `findings --all` to list codes.")
    check, f = hit
    if a.action == "reject" and not a.reason:
        raise SystemExit("reject needs --reason (one line is enough). It's how the check learns what isn't a problem.")
    if a.action == "refine" and not (a.refinement or a.reason):
        raise SystemExit("refine needs --refinement: what should change about the proposed fix.")
    review = ledger.load_review(a.kb, check).get(f["id"])
    entry = ledger.append(a.kb, {
        "ref": f["id"], "check": check, "kind": f["kind"], "where": f["where"], "severity": f["severity"],
        "recommended_action": f["recommended_action"], "confidence": f["confidence"],
        "reviewer_agent_action": review["action"] if review else None,
        "human_action": a.action, "decided_by": a.by, "source": a.source,
        "reason": a.reason or "", "refinement": a.refinement or "", "pr": a.pr or "",
        "minutes": a.minutes,
    })
    agreed = "agrees with" if entry["human_action"] == entry["recommended_action"] else "differs from"
    print(f"recorded: {entry['ref']} {entry['human_action']} by {entry['decided_by']} "
          f"({agreed} the recommendation: {entry['recommended_action']})")
    return 0


# --- Learning loop --------------------------------------------------------------------------

def cmd_stats(a) -> int:
    root = a.kb
    entries = ledger.read_ledger(root)
    s = autonomy.settings(root)
    rows = [r for r in autonomy.levels(root, entries) if r["votes_total"]]
    if a.json:
        print(json.dumps([{k: (dict(v) if hasattr(v, "items") else v) for k, v in r.items() if k != "pairs"}
                          for r in rows], indent=2, default=str))
        return 0
    votes = ledger.votes(entries)
    simulated = sum(bool(e.get("simulated")) for e in entries)
    print(f"Review ledger: {len(entries)} decisions, {len(votes)} first-time human reviews"
          + (f" ({simulated} simulated, from the example)" if simulated else ""))
    print(f"Graduation bar: ≥ {s['agreement_threshold']:.0%} agreement over ≥ {s['min_decisions']} reviews "
          f"(last {s['window']} per kind)\n")
    if not rows:
        print("No decisions yet. Record one with `record`.")
        return 0
    print(f"{'CHECK / KIND':<46} {'VOTES':>5} {'AGREE':>6}  {'ACC':>3} {'REJ':>3} {'REF':>3}  LVL  NOTE")
    for r in rows:
        h = r["human_actions"]
        print(f"{r['key']:<46} {r['votes']:>5} {pct(r['agreement']):>6}  {h['accept']:>3} {h['reject']:>3} "
              f"{h['refine']:>3}  {r['level']:>3}  {r['note']}")
    print()
    by_check: dict[str, list[dict]] = {}
    for v in votes:
        by_check.setdefault(v["check"], []).append(v)
    for check, vs in sorted(by_check.items()):
        agree = sum(v["recommended_action"] == v["human_action"] for v in vs)
        print(f"{check:<46} {len(vs):>5} {pct(agree / len(vs)):>6}   (all kinds)")
    total = sum(v["recommended_action"] == v["human_action"] for v in votes)
    print(f"{'overall':<46} {len(votes):>5} {pct(total / len(votes)):>6}")
    rv = [v for v in votes if v.get("reviewer_agent_action") in ledger.ACTIONS]
    if rv:
        ra = sum(v["reviewer_agent_action"] == v["human_action"] for v in rv)
        print(f"{'reviewer agent vs. human':<46} {len(rv):>5} {pct(ra / len(rv)):>6}")
    mins = [v["minutes"] for v in votes if isinstance(v.get("minutes"), (int, float))]
    if mins:
        print(f"\nMedian review time: {sorted(mins)[len(mins) // 2]} min per finding")
    return 0


def cmd_autonomy(a) -> int:
    root = a.kb
    rows = autonomy.levels(root)
    levels = autonomy.check_levels(rows)
    print("Autonomy level per check (0 human · 1 agent pre-review · 2 auto-accept · 3 self-maintaining)")
    for check, lvl in levels.items():
        print(f"  {check:<24} level {lvl}: {autonomy.LEVEL_NAMES[lvl]}")
    print("\nPer kind:")
    for r in rows:
        print(f"  L{r['level']}  {r['key']:<46} {r['votes']:>3} votes {pct(r['agreement']):>5}  {r['note']}")
    auto = [f for f in _open_findings(root, None, False) if f["auto_accept"]]
    print(f"\nOpen findings that would auto-accept now: {len(auto)}")
    for f in auto:
        print(f"  {f['id']}  {f['message']}")

    if a.write:
        path = ledger.state_dir(root) / "autonomy.json"
        before = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        now = {r["key"]: {"level": r["level"], "eligible": r["eligible"], "agreement": r["agreement"],
                          "votes": r["votes"]} for r in rows}
        for k, v in now.items():
            old = before.get(k, {})
            if old and old.get("level") != v["level"]:
                print(f"  CHANGE: {k} level {old.get('level')} → {v['level']}")
            elif old and not old.get("eligible") and v["eligible"]:
                print(f"  NEW: {k} is now eligible for auto-accept")
        path.write_text(json.dumps(now, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"\nwrote {path.relative_to(root)}")
    return 0


def cmd_learn(a) -> int:
    cal_path, lessons_path, cal = autonomy.learn(a.kb, DEFAULT_ACTION)
    print(f"wrote {cal_path.relative_to(a.kb)} ({len(cal)} calibrated kinds)")
    for k, v in sorted(cal.items()):
        print(f"  {k}: now recommends {v['recommended_action']} ({v['confidence']}): {v['basis']}")
    print(f"wrote {lessons_path.relative_to(a.kb)}")
    print("The next run of each check uses both. Re-run the checks to see updated recommendations.")
    return 0


# --- Reviewer agent -------------------------------------------------------------------------

def cmd_reviewer_prompt(a) -> int:
    root = a.kb
    report = ledger.load_report(root, a.check)
    if report is None:
        raise SystemExit(f"no report for {a.check}; run the check first")
    prompt = (root / "system" / "prompts" / "reviewer.md").read_text(encoding="utf-8")
    lessons = _lessons(root)
    # Independence: the reviewer must not see the system's own recommendation.
    hidden = {"recommended_action", "confidence", "basis", "status"}
    findings = [{k: v for k, v in f.items() if k not in hidden} for f in report.get("findings", [])]
    print(prompt.rstrip())
    print("\n---\n\n## Review lessons (from the ledger)\n")
    print(lessons.rstrip())
    print(f"\n---\n\n## Findings to review: {a.check}, {report.get('date', '')}\n")
    print("```json")
    print(json.dumps(findings, indent=2, ensure_ascii=False))
    print("```")
    return 0


def _reply_json(text: str, who: str) -> dict:
    """The one JSON object in an agent's reply. Agents sometimes wrap it in prose or a code fence."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise SystemExit(f"no JSON object in {who}'s reply; nothing saved")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{who}'s reply isn't valid JSON ({e}); nothing saved")


def cmd_ingest_review(a) -> int:
    data = _reply_json(sys.stdin.read(), "the reviewer agent")
    report = ledger.load_report(a.kb, a.check) or {"findings": []}
    known = {f["id"] for f in report["findings"]}
    reviews = [r for r in data.get("reviews", []) if r.get("id") in known and r.get("action") in ledger.ACTIONS]
    dropped = len(data.get("reviews", [])) - len(reviews)
    out = {"check": a.check, "date": dt.date.today().isoformat(), "reviews": reviews}
    path = ledger.reports_dir(a.kb) / f"{a.check}.review.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"saved {len(reviews)} reviewer-agent opinions to {path.relative_to(a.kb)}"
          + (f" (ignored {dropped} with unknown codes or actions)" if dropped else ""))
    return 0


# --- Check agents (checks 2-5) --------------------------------------------------------------

REPORT_TITLE = {
    "schema-integrity": "Schema integrity report",
    "semantic-integrity": "Semantic integrity report",
    "cohesion-redundancy": "Organizational cohesion & redundancy report",
    "proactive-enrichment": "Proactive enrichment report",
    "analytical-gaps": "Analytical gaps report",
}
LEVELS = ("high", "medium", "low")
FINDING_FIELDS = set(Finding.__dataclass_fields__)
REPORT_KEYS = {"check", "date", "title", "counts", "findings", "suppressed"}


def _lessons(root: Path) -> str:
    path = ledger.state_dir(root) / "review-lessons.md"
    return path.read_text(encoding="utf-8").rstrip() if path.exists() else "(none yet)"


def _check_prompt(root: Path, check: str) -> str:
    prompts = root / "system" / "prompts"
    parts = [(prompts / "_shared-rules.md").read_text(encoding="utf-8").rstrip(),
             (prompts / f"{check}.md").read_text(encoding="utf-8").rstrip()]
    report = ledger.load_report(root, check)
    if report and report.get("date") == dt.date.today().isoformat() and report.get("findings"):
        # Checks 2-3: the deterministic pass already ran today. Show its findings so the agent adds
        # judgment instead of repeating them.
        found = json.dumps([{k: f[k] for k in ("id", "kind", "where", "message")} for f in report["findings"]],
                           indent=2, ensure_ascii=False)
        parts.append("## Already found by the deterministic pass today (don't repeat these)\n\n```json\n" + found + "\n```")
    parts.append("## Review lessons (from the ledger)\n\n" + _lessons(root))
    return "\n\n---\n\n".join(parts) + "\n"


def cmd_check_prompt(a) -> int:
    print(_check_prompt(a.kb, a.check), end="")
    return 0


SCOPED_CHECKS = ("semantic-integrity", "cohesion-redundancy")
SCOPED_NOTE = """## This run covers only the pages below

The knowledge base is too large to read in one prompt, so this prompt holds the pages changed since the last run and the
pages most related to them. Read nothing else. Skip any step of the procedure that needs the whole base (the
findability test, the folder-structure review). Report problems that involve at least one changed page; the unchanged
pages are there so you can compare against them.
"""


def _watermark(root: Path, check: str) -> str | None:
    path = ledger.state_dir(root) / "last-run.json"
    marks = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return marks.get("commits", {}).get(check)


def cmd_check_prompts(a) -> int:
    """Write the agent prompts for a check into a folder, one file per call, and say how many.
    A small base, or one with no usable commit recorded, gets one prompt: the full read. So does any base
    when CANONICAL_FULL_READ is `true`."""
    cfg = json.loads((a.kb / "system" / "config.json").read_text(encoding="utf-8")).get("scope", {})
    full_read = cfg.get("full_read_tokens", scope.FULL_READ_TOKENS)
    group = cfg.get("group_tokens", scope.GROUP_TOKENS)
    base = _check_prompt(a.kb, a.check)
    since = _watermark(a.kb, a.check)
    a.out.mkdir(parents=True, exist_ok=True)
    for old in a.out.glob("*.md"):
        old.unlink()
    groups = None
    forced = os.environ.get("CANONICAL_FULL_READ", "").lower() == "true"
    if a.check in SCOPED_CHECKS and since and not forced and scope.base_tokens(a.kb) > full_read:
        try:
            groups = scope.plan(a.kb, since, a.check, group - scope.tokens(base + SCOPED_NOTE),
                                cfg.get("search_matches", scope.MATCHES))
        except subprocess.CalledProcessError:
            print(f"note: commit {since[:10]} from system/state/last-run.json isn't in this checkout (a shallow clone, "
                  "or rewritten history), so this run reads everything. In CI, check out with full history.", file=sys.stderr)
    if groups is None:
        (a.out / "1.md").write_text(base, encoding="utf-8")
        print("1 prompt: full read")
    else:
        for n, g in enumerate(groups, 1):
            (a.out / f"{n}.md").write_text(base + "\n---\n\n" + SCOPED_NOTE + "\n" + scope.render(a.kb, g), encoding="utf-8")
        print(f"{len(groups)} prompts: {sum(len(g['changed']) for g in groups)} changed pages since {since[:10]}")
    return 0


def _agent_finding(r: dict) -> tuple[Finding | None, str]:
    """Validate one finding from an agent's reply. Returns (finding, "") or (None, why it was dropped)."""
    if not isinstance(r, dict):
        return None, "not an object"
    missing = [k for k in ("severity", "kind", "where", "message") if not str(r.get(k, "")).strip()]
    if missing:
        return None, f"missing {', '.join(missing)}"
    if r["severity"] not in LEVELS:
        return None, f"severity {r['severity']!r}"
    if not re.fullmatch(r"[a-z][a-z0-9_]*", str(r["kind"])):
        return None, f"kind {r['kind']!r} isn't snake_case"
    evidence = r.get("evidence") or []
    evidence = [evidence] if isinstance(evidence, str) else [str(e) for e in evidence if str(e).strip()]
    if not evidence:
        return None, "no evidence (shared rule 2: evidence or it didn't happen)"
    rec = r.get("recommended_action") if r.get("recommended_action") in ledger.ACTIONS else ""
    conf = r.get("confidence") if rec and r.get("confidence") in LEVELS else ""
    details = r.get("details") if isinstance(r.get("details"), dict) else {}
    return Finding(severity=r["severity"], kind=r["kind"], where=str(r["where"]).strip(),
                   message=" ".join(str(r["message"]).split()), proposed_fix=str(r.get("proposed_fix", "")).strip(),
                   evidence=evidence, recommended_action=rec, confidence=conf, origin="agent",
                   details=details), ""


def cmd_ingest_findings(a) -> int:
    # One reply from stdin, or the replies of a scoped run's parallel calls (one file each).
    replies = [_reply_json(f.read_text(encoding="utf-8"), f"the {a.check} agent") for f in a.replies] \
        or [_reply_json(sys.stdin.read(), f"the {a.check} agent")]
    if not all(isinstance(r.get("findings"), list) for r in replies):
        raise SystemExit(f"the {a.check} agent's reply has no \"findings\" list; nothing saved")
    data = {**{k: v for r in replies for k, v in r.items()}, "findings": [f for r in replies for f in r["findings"]]}
    today = dt.date.today().isoformat()
    title, extra, base = REPORT_TITLE[a.check], {}, []
    if a.merge:
        report = ledger.load_report(a.kb, a.check)
        if report and report.get("date") == today:
            kept = [f for f in report["findings"] + report.get("suppressed", []) if f.get("origin", "code") != "agent"]
            base = [Finding(**{k: v for k, v in f.items() if k in FINDING_FIELDS}) for f in kept]
            extra = {k: v for k, v in report.items() if k not in REPORT_KEYS}
        else:
            print(f"note: no deterministic {a.check} report from today; the agent's findings are the whole report",
                  file=sys.stderr)
    seen = {(f.kind, f.where) for f in base}
    added, dropped = [], []
    for r in data["findings"]:
        f, why = _agent_finding(r)
        if f is None:
            dropped.append(why)
        elif (f.kind, f.where) in seen:
            dropped.append(f"duplicate of an existing {f.kind} finding at {f.where}")
        else:
            seen.add((f.kind, f.where))
            added.append(f)
    extra.update({k: v for k, v in data.items() if k not in ("findings", "check", "date")})  # e.g. findability
    write_report(a.kb, a.check, title, base + added, extra)
    if a.check in ("proactive-enrichment", "analytical-gaps", *SCOPED_CHECKS):
        # Move the watermark forward, so next week's run looks only at what's new. The scoped checks
        # keep a commit instead of a time: the next run lists the pages changed since it.
        path = ledger.state_dir(a.kb) / "last-run.json"
        marks = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if a.check in SCOPED_CHECKS:
            try:
                marks.setdefault("commits", {})[a.check] = _git(a.kb, "rev-parse", "HEAD").strip()
            except (subprocess.CalledProcessError, FileNotFoundError):
                pass  # not a git checkout: every run stays a full read
        else:
            marks[a.check] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        path.write_text(json.dumps(marks, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ingested {len(added)} agent findings" + (f"; dropped {len(dropped)}:" if dropped else ""))
    for why in dropped:
        print(f"  dropped: {why}")
    return 0


# --- Proposing fixes as a pull request ------------------------------------------------------

def _applicable(root: Path, check: str) -> list[dict]:
    """Open findings a fix agent may apply exactly as written. Everything else waits for a person."""
    s = autonomy.settings(root)
    out = []
    for f in _open_findings(root, check, False):
        fix = (f.get("proposed_fix") or "").lower()
        if (f["recommended_action"] == "accept" and fix and f["kind"] not in s["never_auto"]
                and not any(w in fix for w in autonomy.ALWAYS_HUMAN_WORDS)):
            out.append(f)
    return out


def cmd_fix_prompt(a) -> int:
    items = _applicable(a.kb, a.check)
    if not items:
        return 0  # nothing to apply; propose.sh opens no pull request
    print((a.kb / "system" / "prompts" / "apply-fixes.md").read_text(encoding="utf-8").rstrip())
    print(f"\n---\n\n## Findings to apply: {a.check}\n")
    print("```json")
    print(json.dumps([{k: f.get(k) for k in ("id", "severity", "kind", "where", "message", "proposed_fix", "evidence")}
                      for f in items], indent=2, ensure_ascii=False))
    print("```")
    return 0


def cmd_ingest_fixes(a) -> int:
    data = _reply_json(sys.stdin.read(), "the fix agent")
    known = {f["id"] for f in _applicable(a.kb, a.check)}
    applied = [x for x in data.get("applied", []) if isinstance(x, dict) and x.get("id") in known]
    skipped = [x for x in data.get("skipped", []) if isinstance(x, dict) and x.get("id") in known]
    out = {"check": a.check, "date": dt.date.today().isoformat(), "applied": applied, "skipped": skipped}
    path = ledger.reports_dir(a.kb) / f"{a.check}.fixes.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"fix agent: {len(applied)} applied, {len(skipped)} skipped → {path.relative_to(a.kb)}")
    return 0


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout


# Paths (relative to the KB root) a proposal may touch. Everything else is the owner's: the rest of
# system/state (the ledger is written only by people's decisions), prompts, config, AGENTS.md, and
# anything outside the KB. last-run.json is the checks' own watermark, moved forward by the runtime.
PROPOSAL_PATHS = ("analytics-reference/", "execution/", "system/reports/", "system/state/last-run.json",
                  "INDEX.md", "index.json")
CERT_FIELD = re.compile(r"^[+-](certified_on|certified_by|certified_sha)\s*:\s*\S")  # an empty one certifies nothing


def cmd_proposal_check(a) -> int:
    root = a.kb.resolve()
    prefix = _git(root, "rev-parse", "--show-prefix").strip()  # KB root relative to the repo top
    problems = []
    changed = _git(root, "status", "--porcelain", "--untracked-files=all", ":/").splitlines()
    for line in changed:
        path = line[3:].split(" -> ")[-1].strip('"')
        if not path.startswith(prefix):
            problems.append(f"{path}: outside the knowledge base")
            continue
        rel = path[len(prefix):]
        if not rel.startswith(PROPOSAL_PATHS):
            problems.append(f"{rel}: not something a check may change (only {', '.join(PROPOSAL_PATHS)})")
            continue
        if not rel.endswith(".md") or rel.startswith("system/"):
            continue
        head = subprocess.run(["git", "-C", str(root), "show", f"HEAD:./{rel}"], capture_output=True, text=True).stdout
        if re.search(r"^type:\s*query\s*$", head, re.M):
            problems.append(f"{rel}: edits a certified query (only its owner changes one, by re-certifying)")
            continue
        if line.startswith("??"):  # a new file: every line is an added line
            diff = "".join("+" + l for l in (root / rel).read_text(encoding="utf-8").splitlines(True))
        else:
            diff = _git(root, "diff", "--unified=0", "--no-color", "HEAD", "--", rel)
        for d in diff.splitlines():
            if d.startswith(("+++", "---")):
                continue
            if re.match(r"^\+status:\s*reviewed\s*$", d):
                problems.append(f"{rel}: sets status: reviewed (only a person does that)")
            if CERT_FIELD.match(d):
                problems.append(f"{rel}: changes a certification field ({d[1:].split(':')[0]})")
    if problems:
        print("proposal refused:")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"proposal ok: {len(changed)} changed paths, all inside the knowledge base, no certification or status changes")
    return 0


def cmd_pr_body(a) -> int:
    root = a.kb
    path = ledger.reports_dir(root) / f"{a.check}.fixes.json"
    fixes = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"applied": [], "skipped": []}
    items = {f["id"]: f for f in _open_findings(root, a.check, False)}
    applied = [x for x in fixes["applied"] if x["id"] in items]
    skipped = {x["id"]: x.get("reason", "") for x in fixes["skipped"]}
    rest = [f for ref, f in items.items() if ref not in {x["id"] for x in applied}]
    title = delivery.CHECK_TITLE.get(a.check, a.check)
    lines = [
        f"The scheduled **{title.lower()}** check ran on {dt.date.today().isoformat()} and applied the fixes it "
        "could make exactly as written. **Nothing merges without a person.** Review each change, then merge or close.",
        "",
        f"### Applied in this PR ({len(applied)})",
        "",
        "| Code | Severity | Finding | Change |",
        "|---|---|---|---|",
    ]
    for x in applied:
        f = items[x["id"]]
        files = ", ".join(f"`{p}`" for p in x.get("files", []))
        lines.append(f"| `{f['id']}` | {f['severity']} | {delivery._short(f['message'], 100)} | "
                     f"{delivery._short(x.get('summary', ''), 100)} {files} |")
    if rest:
        lines += ["", f"### Needs your input ({len(rest)}, not changed here)", ""]
        for f in rest:
            why = skipped.get(f["id"]) or f"recommended {f['recommended_action']}"
            lines.append(f"- `{f['id']}` [{f['severity']}] {delivery._short(f['message'], 110)} ({why})")
    lines += [
        "",
        "### How to review",
        "",
        "Run the `review-kb-checks` skill in your LLM tool and give it this PR. For each code: **accept** keeps the "
        "change, **reject** reverts it (give one line on why, so the check stops repeating it), **refine** edits it. "
        "The skill records every decision in `system/state/review-ledger.jsonl` on this branch and pushes, so the "
        "decisions merge with the fixes. Findings under *Needs your input* can be handled in the same session.",
        "",
        f"Full report: `system/reports/{a.check}.md` on this branch.",
        "",
        "_Opened by the scheduled run (`system/jobs/propose.sh`). The fix agent only gets findings the system "
        "recommends accept, never definition changes, certifications, or gaps, and `cli.py proposal-check` refuses any "
        "change that sets `status: reviewed`, edits a certified query, or touches files outside the knowledge base._",
    ]
    print("\n".join(lines))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_)
        p.add_argument("kb", type=Path)
        p.set_defaults(fn=fn)
        return p

    p = add("notify", cmd_notify, "post (or print) one summary per check")
    p.add_argument("--check", action="append", choices=ledger.CHECKS)
    p.add_argument("--to", choices=["stdout", "slack"])
    p.add_argument("--send", action="store_true", help="actually post (also needs the webhook env var)")
    p.add_argument("--pr", help="link this pull request of proposed fixes in the summary")
    p.add_argument("--note", help="what went wrong in the run, shown in the summary")

    p = add("findings", cmd_findings, "list findings awaiting review")
    p.add_argument("--check", choices=ledger.CHECKS)
    p.add_argument("--all", action="store_true", help="include already-decided findings")
    p.add_argument("--json", action="store_true")

    p = add("show", cmd_show, "one finding in full")
    p.add_argument("ref")
    p.add_argument("--json", action="store_true")

    p = add("record", cmd_record, "record a decision in the review ledger")
    p.add_argument("ref")
    p.add_argument("action", choices=ledger.ACTIONS)
    p.add_argument("--by", required=True, help="who decided")
    p.add_argument("--reason")
    p.add_argument("--refinement")
    p.add_argument("--pr")
    p.add_argument("--minutes", type=float)
    p.add_argument("--source", choices=["human", "auto"], default="human")

    p = add("stats", cmd_stats, "agreement rates from the review ledger")
    p.add_argument("--json", action="store_true")

    p = add("autonomy", cmd_autonomy, "autonomy level per finding kind")
    p.add_argument("--write", action="store_true", help="save system/state/autonomy.json and report changes")

    add("learn", cmd_learn, "update calibration.json and review-lessons.md")

    p = add("check-prompt", cmd_check_prompt, "print a check's full agent prompt")
    p.add_argument("check", choices=ledger.CHECKS[1:])
    p = add("check-prompts", cmd_check_prompts, "write a check's agent prompts, one file per call, into a folder")
    p.add_argument("check", choices=ledger.CHECKS[1:])
    p.add_argument("out", type=Path)
    p = add("ingest-findings", cmd_ingest_findings, "write the report from the check agent's reply (stdin or files)")
    p.add_argument("check", choices=ledger.CHECKS[1:])
    p.add_argument("replies", nargs="*", type=Path, help="reply files of a scoped run; stdin when none")
    p.add_argument("--merge", action="store_true", help="keep today's deterministic findings (checks 2-3)")
    p = add("reviewer-prompt", cmd_reviewer_prompt, "print the reviewer agent's prompt")
    p.add_argument("check", choices=ledger.CHECKS)
    p = add("ingest-review", cmd_ingest_review, "save the reviewer agent's reply (stdin)")
    p.add_argument("check", choices=ledger.CHECKS)

    p = add("fix-prompt", cmd_fix_prompt, "print the fix agent's prompt (empty if nothing to apply)")
    p.add_argument("check", choices=ledger.CHECKS)
    p = add("ingest-fixes", cmd_ingest_fixes, "save the fix agent's reply (stdin)")
    p.add_argument("check", choices=ledger.CHECKS)
    add("proposal-check", cmd_proposal_check, "refuse changes a scheduled run may not propose")
    p = add("pr-body", cmd_pr_body, "print the pull request description")
    p.add_argument("check", choices=ledger.CHECKS)

    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
