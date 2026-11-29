# Demo: the same question, with and without Canonical

Two runs of the same model get the same question, the same prompt, and the same read-only warehouse.
One of them also gets Lumen's knowledge base (`examples/lumen`). The transcripts feed the
side-by-side replay on the Canonical page.

```bash
python3 demo/warehouse/build.py      # build the fake warehouse (about 3 seconds, ignored by Git)
python3 demo/warehouse/query.py --tables
python3 demo/record.py               # record every question, both sides (needs the claude CLI, signed in)
python3 demo/record.py --condense    # add each answer's short version, for the page
```

| File | What it is |
|---|---|
| `warehouse/build.py` | Generates Lumen's warehouse from a fixed seed: Stripe, Salesforce, the planning export, NetSuite accounts payable, product events, and the modeled tables |
| `warehouse/query.py` | Read-only SQL. Emulates `last_day`, `dateadd`, `datediff`, and `date_trunc`, so certified Snowflake SQL runs as written |
| `questions.json` | The four questions, who asks each one, the shared prompt, and what each one tests |
| `record.py` | Runs `claude -p` in a fresh temporary folder per side. It allows only file reads and `query.py`: no web, no MCP servers, no writes. Writes `transcripts/<question>.<side>.json` |

## The four demos

In each one, the fact that decides the right answer is in Lumen's knowledge base, not in the data. A
capable model with full warehouse access has no way to know it.

- **Finance.** Acme Logistics signed Lumen's first "Launch Program" contract on 2026-10-14: an add-on
  worth $216K a year, with the first 3 months free. Only the order form says that. Stripe shows an
  `active` subscription with a 100%-off coupon, and Salesforce shows the full amount. Every modeled
  table counts it, so October NRR reads **105.9%**. Lumen's ARR definition leaves out free months,
  which gives **102.5%**. The planning model's "ARR" line also includes one-time implementation fees
  (×12). Like for like, Lumen is **$49K ahead** of plan. Compared raw, it looks behind.
- **BizOps.** Snowflake and Datadog are bought through AWS Marketplace, so accounts payable shows
  one $871K "Amazon Web Services" bill, and NetSuite lists the old Snowflake and Datadog vendors as
  inactive. Real AWS hosting is $517K, Snowflake is $264K and Datadog is $90K. Renewal dates and
  notice periods live only in the vendor register.
- **Operations.** Lumen starts charging sales tax in Texas and New York on 2027-01-01. Stripe has
  each customer's billing address, and its `tax_exempt` flag says `none` for everyone. Lumen's tax
  memo sources tax to where a customer's users work (from the order form), and billing ops holds
  exemption certificates. Both are in `register.sales-tax`. By billing address the list is 255
  customers and about **$112K** a year. By Lumen's rules it's 257 customers and about **$118K**,
  and 22 customers differ: 7 exempt nonprofits and public bodies would be taxed, and 12 large
  accounts billed out of state with users in Texas or New York would be missed (about $19K a year
  of tax Lumen would owe without having collected it).
- **Product / data science.** Lumen's activation definition needs a second person: 3+ workflow
  runs by 2+ users within 14 days, because a December 2025 analysis found solo trials almost never
  pay. The warehouse's `fct_signup_funnel.activated_at` is only the first run, and invites aren't
  tracked. Read naively, October's funnel leaks at paying (299 ran a workflow, 32 paid). By Lumen's
  definition, the biggest leak is getting a second teammate in (299 ran a workflow, 73 activated).

`record.py --condense` adds a short version of each answer (`answer_short`) for the page. The same
model writes it from the full answer alone, with no tools, data or knowledge base, and is told to
keep every conclusion and number as stated, even ones it thinks are wrong. The full answer stays in
the transcript, and the page shows it under "Full answer".

`record.py` computes the right answers from the certified queries and the generator's ground truth
(`warehouse/build/facts.json`), and saves them as each transcript's `answer_key`.

## Publishing to the site

Copy the transcripts into the site repo, where the page picks them up at build time:

```bash
cp demo/transcripts/*.json ../site/src/data/demo/transcripts/
```

Lumen, its customers, and every number here are fictional.
