# system/

Production code that keeps the knowledge base true: scheduled jobs, the prompts they run, and the five automated checks. Leave this empty for the first few weeks, while you write your first artifacts.

**When to turn it on** (week 4 in [docs/07-adoption.md](https://github.com/ravenclaw-99/canonical/blob/main/docs/07-adoption.md)):

Follow [*Running the system on your own knowledge base*](https://github.com/ravenclaw-99/canonical/blob/main/docs/07-adoption.md#running-the-system-on-your-own-knowledge-base). In short: copy the example's `system/` here without its reports, fixtures and state, bring Canonical's `tools/`, replace every value in `config.json` with yours, run schema integrity once by hand, then schedule it daily. Add the weekly checks once you have about 20 artifacts.

How the checks work: [docs/05-system.md](https://github.com/ravenclaw-99/canonical/blob/main/docs/05-system.md). How they run: [docs/06-runtime.md](https://github.com/ravenclaw-99/canonical/blob/main/docs/06-runtime.md).
