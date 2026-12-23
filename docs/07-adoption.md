# 07 — Adoption

You don't need a data team, a semantic layer, or a migration project to start. You need a repo and the discipline to write things down.

## The first 30 days

### Week 1: three metrics
Pick the three numbers leadership argues about most. For each one, write a metric artifact with a real owner. If the number goes to leadership or the board, certify its query too: reconcile it against an independent source. You'll run into entity disagreements right away. Write those down too.

### Week 2: sources and registers
Write a source artifact for every system behind those metrics, and put most of the effort into **known issues**. Start the finance registers: the vendor list and AP/AR conventions. Create the key-tables register for the tables your three metrics read: copy `blanks/key-tables.md` to `analytics-reference/data/key-tables.md`. The daily check needs it, [in that exact layout](03-analytics-reference.md#the-key-tables-register).

### Week 3: one skill
Pick the recurring task that eats the most analyst time (often the forecast-vs-forecast comparison or the monthly flux) and write it as a skill. Run it with your AI agent. Fix the skill, not the output.

### Week 4: turn on the system
Schedule **schema integrity** daily (see *Running the system on your own knowledge base* below), so drift gets caught from day one. It also runs everything in `tools/kb.py check`: broken links, missing owners, edits after certification. Log one real decision with an expected outcome and a review date.

### Month 2: the weekly checks
Add semantic integrity and cohesion/redundancy once you have about 20 artifacts. Add proactive enrichment and analytical gaps once the GitHub, Slack, and Drive connections are in place. Keep all of them human-in-the-loop until their proposals are reliably right.

At the end of 30 days: about 20 artifacts, a skill that saves real hours, and a check that keeps it honest.

## Running the system on your own knowledge base

The jobs in `system/jobs/` call Canonical's `tools/` folder (standard-library Python, no install). Your knowledge base needs a copy of it, or a path to one:

1. **Copy the system.** From your knowledge base's root, with `path/to/canonical` as your clone of this repo:
   ```bash
   cp -R path/to/canonical/examples/lumen/system/. system/
   rm -rf system/reports system/fixtures system/state/*
   ```
   What you delete is Lumen's: its reports, its simulated warehouse, and its review history. Keep `system/.gitignore`; it keeps the exported catalog out of the run's pull requests.
2. **Bring the tools.** Either vendor them, so the version is pinned in your repo:
   ```bash
   mkdir -p .canonical && cp -R path/to/canonical/tools .canonical/tools
   ```
   or add Canonical as a submodule at `.canonical/` (`git submodule add https://github.com/ravenclaw-99/canonical .canonical`). The jobs look for `$CANONICAL_TOOLS`, then `.canonical/tools`, then `../../tools`; set `CANONICAL_TOOLS` if yours live elsewhere.
3. **Edit `system/config.json`.** Every value in it is Lumen's:

   | Key | Change it to |
   |---|---|
   | `warehouse` | Your warehouse, its schemas, and the same schemas in `catalog_query` |
   | `key_tables_register` | The id of your key-tables register (`register.key-tables` if you kept the blank's) |
   | `canonical_terms` | Each governed term, mapped to the one metric or framework that defines it. Start with your three |
   | `structure.folders` | Only if you renamed or added folders |
   | `enrichment` | Your GitHub repositories, Slack channels and Drive folders. Check 4 reads these and nothing else |
   | `gaps` | The channels where people ask data questions, and the folders their analyses live in |
   | `autonomy` | Leave it. `auto_accept` starts empty |

   Then edit `system/schedule.md`: the reviewers and the channel in it are Lumen's too.
4. **Check that you have the review skill.** Every summary tells the owner to run `review-kb-checks`. It comes with `templates/`; if you started another way, copy `templates/execution/skills/review-kb-checks/` into `execution/skills/`.
5. **Run it once by hand**, from your knowledge base's root:
   ```bash
   python3 .canonical/tools/kb.py check .
   WAREHOUSE_URL="postgres://..." system/jobs/catalog.sh
   system/jobs/run.sh schema-integrity
   ```
   For a warehouse other than Postgres, set `CATALOG_CMD` instead (see the top of `system/jobs/catalog.sh`). Without either, the check reports `no_catalog` and still checks the knowledge base itself.
6. **Schedule it.** Copy `.github/workflows/kb-checks.yml` to the same path in your repo.
   - Set the repo variable `CANONICAL_KB_ROOT` to your knowledge base's folder (`.` if it's the whole repo).
   - Add the secret `WAREHOUSE_URL`, or the variable `CATALOG_CMD`.
   - Delete the Tuesday and Friday `cron` lines until month 2. The workflow schedules all five checks as shipped.

   It stays a dry run, printing its summaries to the job log, until you set the variables described at the top of the file.
7. **For the weekly checks, add an agent** (`AGENT_CMD`), and for proactive enrichment and analytical gaps, its [MCP servers](06-runtime.md#mcp-servers-in-the-scheduled-run).

## By function

**Finance.** Own `metrics/`, `data/certified-queries/`, `finance/`, and `models/`. The ARR bridge and the vendor register are your anchors.

**BizOps / strategy.** Own `frameworks/` and `history/`, and make decision reviews a standing agenda item.

**Product.** Own `product/` (what "active" and "activated" mean) and the funnel metrics. Every experiment readout becomes an analysis.

**Data science.** Own `data/sources/` and `data/entities/`, keep known issues current, and maintain the warehouse tooling.

## Common failure modes

- **Boiling the ocean.** Documenting 200 metrics on day one. Start with three.
- **Stamping without checking.** Certified means someone reconciled the query. If nobody has, leave the stamp off; the metric is still useful without it.
- **Plain files and bare links.** `kb.py check` flags a file without frontmatter, or a `[[link]]` with no edge behind it, and the daily check reports it. Add knowledge through the `process-documentation` skill.
- **Skills that redefine metrics.** Skills should link to the reference, never copy it.
- **Treating it as documentation.** It isn't a wiki you update after the work. It's where the work happens.
