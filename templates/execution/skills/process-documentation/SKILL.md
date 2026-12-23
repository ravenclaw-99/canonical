---
name: process-documentation
description: Turn a document, a Slack thread, an analysis or a decision into knowledge-base nodes with typed edges, then check them and open a draft pull request. Use whenever anyone, human or agent, adds or changes knowledge in analytics-reference/ or execution/, including the write-back step of another skill.
---

# Process documentation

Every Markdown file under `analytics-reference/` and `execution/` is a node: frontmatter with `id`, `type`, `title`, `owner`, `status` and `updated`, plus its edges. `python3 <tools>/kb.py check .` refuses a plain file and any edge without a relation. This skill is the one way in.

## Inputs
- **Source**: the document, thread, query or analysis to process, with its link.
- **Author**: who is accountable for the new nodes (`unowned` if nobody yet).

## Steps

1. **Search before you write.** Load `index.json` (or run `python3 <tools>/kb.py index .`) and search titles, ids and `question` fields. Prefer an existing node: add a caveat, a history line or an edge to it instead of creating a second node for the same thing.
2. **Split the source into one node per thing.** One metric, one query, one source, one entity, one analysis or one decision per file. Pick its type from: `source`, `register`, `tooling` (the systems and records), `entity`, `query`, `metric`, `model`, `framework`, `analysis`, `decision`. Copy a sibling node of that type, or Canonical's blank for it (`templates/blanks/<type>.md` in the Canonical repository). Put it where its type belongs (`analytics-reference/metrics/`, `.../history/analyses/` and so on).
3. **Write the frontmatter.** New nodes start as `status: draft`. Give the file an `id` of the form `<type>.<slug>`.
4. **Write each edge as a relation**, never as a bare link:

   | Relation | Use it when | From -> to |
   |---|---|---|
   | `computed_by` | a certified query computes the metric | metric -> query |
   | `reads` | it reads raw data from a source | metric or query -> source |
   | `derived_from` | it is built from another of its kind | metric -> metric, query -> query |
   | `cites` | a caveat rests on a source's known issue | metric -> source |
   | `changes` | the decision altered it | decision -> what it changed |
   | `reviews` | it looks back at a decision | analysis -> decision |
   | `uses` | any other dependency, at the same or a lower level | any -> any |
   | `see_also` | related, not a dependency | any -> any |

   A query also lists every warehouse table its SQL reads in `tables: [schema.table]`. A metric with no certified query yet lists the tables it is computed from in `tables:`.
5. **Link in the text with `[[id]]`**, and make sure each linked id is also an edge in one of the two files. A link with no edge is an error.
6. **Check.** Run `python3 <tools>/kb.py check .` and fix every error until it reports zero. Read the warnings: `unlinked_mention` often names an edge you forgot. Run `python3 <tools>/kb.py index .` to refresh `index.json`. `<tools>` is where Canonical's `tools/` folder lives in your checkout (for example `.canonical/tools`).
7. **Open a draft pull request** with the new and changed files, the source link, and the check's last line. People certify and review; you never set `status: reviewed` or certify a query.

## Rules
- A non-Markdown file (SQL, CSV, an image) is an attachment: save it next to the node that uses it and name it in that node's text, or the check warns.
- Never copy a definition. Link to its node.
- If a source disagrees with an existing node, do not overwrite it: add the conflict to that node's History and flag it in the pull request.
- If no relation fits, use `uses` for a dependency and `see_also` for the rest. Do not invent a relation key.

## Output contract
A draft pull request whose branch passes `python3 <tools>/kb.py check .` with 0 errors, and a one-paragraph summary of the nodes added or changed, with ids.
