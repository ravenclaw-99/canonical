#!/usr/bin/env bash
# Export the warehouse catalog (every schema, table and column) for the schema-integrity check.
# Execute from the knowledge-base root.
#
#   system/jobs/catalog.sh [output file]      default: system/state/catalog.json (ignored by Git)
#
# Where the catalog comes from, first match wins:
#   1. $CATALOG_CMD      any command that prints {"columns": [["schema", "table", "column"], ...]},
#                        for Snowflake, BigQuery, Redshift, or anything else with a CLI
#   2. $WAREHOUSE_URL    a read-only Postgres or Supabase connection string: runs the query in
#                        system/config.json → warehouse.catalog_query with psql
#   3. system/fixtures/catalog.json   the example's simulated warehouse
#
# With none of them it exits 1 and writes nothing. Schema integrity then reports `no_catalog`.
set -euo pipefail
OUT="${1:-system/state/catalog.json}"
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

if [[ -n "${CATALOG_CMD:-}" ]]; then
  bash -c "$CATALOG_CMD" >"$tmp"
elif [[ -n "${WAREHOUSE_URL:-}" ]]; then
  query="$(python3 -c "import json; print(json.load(open('system/config.json'))['warehouse']['catalog_query'].strip().rstrip(';'))")"
  psql "$WAREHOUSE_URL" -v ON_ERROR_STOP=1 -At -c "select json_build_object('columns',
    json_agg(json_build_array(q.table_schema, q.table_name, q.column_name))) from ($query) q" >"$tmp"
elif [[ -f system/fixtures/catalog.json ]]; then
  cp system/fixtures/catalog.json "$tmp"
else
  echo "no warehouse catalog: set CATALOG_CMD or WAREHOUSE_URL (see system/jobs/catalog.sh)." >&2
  exit 1
fi

# Only replace the last good catalog with one that has the right shape and isn't empty.
python3 - "$tmp" <<'PY'
import json, sys
try:
    columns = json.load(open(sys.argv[1], encoding="utf-8"))["columns"]
    ok = bool(columns) and all(len(c) == 3 and all(isinstance(x, str) for x in c) for c in columns)
except (ValueError, KeyError, TypeError):
    ok = False
if not ok:
    sys.exit('the catalog must be {"columns": [["schema", "table", "column"], ...]} with at least one column')
print(f"catalog: {len(columns)} columns in {len({tuple(c[:2]) for c in columns})} tables", file=sys.stderr)
PY
mkdir -p "$(dirname "$OUT")"
cp "$tmp" "$OUT"
