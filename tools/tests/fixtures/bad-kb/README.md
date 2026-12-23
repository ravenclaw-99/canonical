A fixture knowledge base that `kb.py check` must reject: a plain file, a relation that does not exist
(`implements`), a relation used on the wrong node types (`reads` from a metric to a query), an edge to a
node that is not there, and SQL whose table is not listed. CI fails if the check passes it.
