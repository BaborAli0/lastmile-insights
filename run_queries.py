"""Run every query in sql/task1_queries.sql against carrybee.db and save each
result to results/<name>.csv. Queries are separated by '-- @name: <name>' lines.

Usage:  python run_queries.py
"""
from pathlib import Path
import re
import sqlite3

import pandas as pd

HERE = Path(__file__).resolve().parent
SQL_FILE = HERE / "sql" / "task1_queries.sql"
OUT = HERE / "results"


def split_queries(text: str) -> dict[str, str]:
    parts = re.split(r"^-- @name:\s*(\S+)\s*$", text, flags=re.M)
    # parts = [header, name1, body1, name2, body2, ...]
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    con = sqlite3.connect(HERE / "carrybee.db")
    for name, sql in split_queries(SQL_FILE.read_text()).items():
        df = pd.read_sql_query(sql, con)
        df.to_csv(OUT / f"{name}.csv", index=False)
        print(f"\n== {name} ({len(df)} rows)")
        print(df.head(40).to_string(index=False))
    con.close()


if __name__ == "__main__":
    main()
