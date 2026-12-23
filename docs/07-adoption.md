# 07 — Adoption

You don't need a data team, a semantic layer, or a migration project to start. You need a repo and the discipline to write things down.

## The first 30 days

### Week 1: three metrics, certified
Pick the three numbers leadership argues about most. For each one, write a metric artifact with a real owner and a certified query, reconciled against an independent source. You'll run into entity disagreements right away. Write those down too.

### Week 2: sources and registers
Write a source artifact for every system behind those metrics, and put most of the effort into **known issues**. Start the finance registers: the vendor list and AP/AR conventions.

### Week 3: one skill
Pick the recurring task that eats the most analyst time (often the forecast-vs-forecast comparison or the monthly flux) and write it as a skill. Run it with your AI agent. Fix the skill, not the output.

### Week 4: turn on the system
Schedule `tools/kb.py check` and **schema integrity** daily (see *Running the system on your own knowledge base* below), so drift gets caught from day one. Log one real decision with an expected outcome and a review date.

### Month 2: the weekly checks
Add semantic integrity and cohesion/redundancy once you have about 20 artifacts. Add proactive enrichment and analytical gaps once the GitHub, Slack, and Drive connections are in place. Keep all of them human-in-the-loop until their proposals are reliably right.

At the end of 30 days: about 20 artifacts, a skill that saves real hours, and a check that keeps it honest.

## Running the system on your own knowledge base

The jobs in `system/jobs/` call Canonical's `tools/` folder (standard-library Python, no install). Your knowledge base needs a copy of it, or a path to one:

1. **Copy the system.** Copy `examples/lumen/system/` into your knowledge base. Delete `reports/`, `fixtures/`, and the files in `state/`: they're Lumen's.
2. **Bring the tools.** Either vendor them, so the version is pinned in your repo:
   ```bash
   mkdir -p .canonical && cp -R path/to/canonical/tools .canonical/tools
   ```
   or add Canonical as a submodule at `.canonical/` (`git submodule add https://github.com/ravenclaw-99/canonical .canonical`). The jobs look for `$CANONICAL_TOOLS`, then `.canonical/tools`, then `../../tools`; set `CANONICAL_TOOLS` if yours live elsewhere.
3. **Edit `system/config.json`**: your warehouse schemas and catalog query, the id of your key-tables register, and `canonical_terms`.
4. **Schedule it.** Copy `.github/workflows/kb-checks.yml` and set the repo variable `CANONICAL_KB_ROOT` to your knowledge base's folder (`.` if it's the whole repo). It stays a dry run until you set the variables described at the top of the file.
5. **Check it runs**, from your knowledge-base root:
   ```bash
   python3 .canonical/tools/kb.py check .
   CATALOG=path/to/catalog.json system/jobs/run.sh schema-integrity
   ```

## By function

**Finance.** Own `metrics/`, `data/certified-queries/`, `finance/`, and `models/`. The ARR bridge and the vendor register are your anchors.

**BizOps / strategy.** Own `frameworks/` and `history/`, and make decision reviews a standing agenda item.

**Product.** Own `product/` (what "active" and "activated" mean) and the funnel metrics. Every experiment readout becomes an analysis.

**Data science.** Own `data/sources/` and `data/entities/`, keep known issues current, and maintain the warehouse tooling.

## Common failure modes

- **Boiling the ocean.** Documenting 200 metrics on day one. Start with three.
- **Uncertified "sources of truth".** If nobody has reconciled the query, it isn't certified, whatever the dashboard says.
- **Plain files and bare links.** A file without frontmatter, or a `[[link]]` with no edge behind it, fails `kb.py check`. Add knowledge through the `process-documentation` skill.
- **Skills that redefine metrics.** Skills should link to the reference, never copy it.
- **Treating it as documentation.** It isn't a wiki you update after the work. It's where the work happens.
