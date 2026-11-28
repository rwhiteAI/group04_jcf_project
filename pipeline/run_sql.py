"""Runs every statement in a .sql file against the DB and prints SELECT results.
Usage (from project root):  .\\venv\\Scripts\\python.exe pipeline\\run_sql.py pipeline\\gold_queries.sql
"""
import sys

import duckdb

DB = "group04_mock.duckdb"  # change to Person A's real DB later
con = duckdb.connect(DB)
sql = open(sys.argv[1], encoding="utf-8").read()
for stmt in sql.split(";"):
    lines = [l for l in stmt.splitlines() if l.strip() and not l.strip().startswith("--")]
    if not lines:
        continue
    res = con.execute(stmt)
    if res.description:
        print([c[0] for c in res.description])
        for row in res.fetchall():
            print(row)
        print()
con.close()