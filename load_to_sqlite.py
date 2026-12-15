"""Load the four CarryBee Excel files into a local SQLite database (carrybee.db).

Datetimes are stored as ISO text 'YYYY-MM-DD HH:MM:SS', which is the format
SQLite's DATE() / julianday() functions expect.

Usage:  python load_to_sqlite.py
"""
from pathlib import Path
import sqlite3

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DB = HERE / "carrybee.db"

TABLES = ["orders", "order_logs", "delivery_men", "customers"]


def main() -> None:
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    for name in TABLES:
        df = pd.read_excel(DATA / f"{name}.xlsx")
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df[col] = df[col].dt.strftime("%Y-%m-%d %H:%M:%S")
            elif df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
                df[col] = df[col].astype(str).str.strip()
        df.to_sql(name, con, index=False)
        print(f"{name:<13} {len(df):>5} rows")
    con.execute("CREATE INDEX idx_orders_dm ON orders(delivery_man_id)")
    con.execute("CREATE INDEX idx_orders_cust ON orders(customer_id)")
    con.execute("CREATE INDEX idx_logs_order ON order_logs(order_id)")
    con.commit()
    con.close()
    print(f"Saved {DB}")


if __name__ == "__main__":
    main()
