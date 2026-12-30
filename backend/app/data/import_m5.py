"""Import one M5 sales split into a fresh SQLite database."""
import argparse
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from .validation import calendar_row, day_columns, integer, price_row, records

META = "id store_id item_id dept_id cat_id state_id"


def load(db, path, fields, transform, sql):
    for line, row in records(path, fields):
        try:
            db.execute(sql, transform(row))
        except (ValueError, sqlite3.IntegrityError) as exc:
            raise ValueError(f"{path.name}:{line}: {exc}") from exc


def import_m5(folder: Path, database: Path, split="validation"):
    if split not in ("validation", "evaluation"):
        raise ValueError("unknown sales split")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN IMMEDIATE;\n" + schema)
        if db.execute("SELECT 1 FROM series LIMIT 1").fetchone():
            raise ValueError("already imported, choose a new database")
        load(db, folder / "calendar.csv", "d date wm_yr_wk", calendar_row,
             "INSERT INTO calendar VALUES (?,?,?)")
        calendar = set()
        previous = None
        for number, stamp in db.execute("SELECT day, sale_date FROM calendar ORDER BY day"):
            current = date.fromisoformat(stamp)
            if number != len(calendar) + 1 or (previous and current - previous != timedelta(days=1)):
                raise ValueError("calendar.csv: nonconsecutive days or dates")
            calendar.add(f"d_{number}")
            previous = current
        load(db, folder / "sell_prices.csv", "store_id item_id wm_yr_wk sell_price",
             price_row, "INSERT INTO prices VALUES (?,?,?,?)")

        path = folder / f"sales_train_{split}.csv"
        days = None
        count = 0
        for line, row in records(path, META):
            try:
                if days is None:
                    days = day_columns(row, calendar)
                key = db.execute("INSERT INTO series VALUES (NULL,?,?,?,?,?,?)",
                                 tuple(row[k] for k in META.split())).lastrowid
                db.executemany("INSERT INTO sales VALUES (?,?,?)",
                               ((key, n, integer(row[d], d)) for n, d in enumerate(days, 1)))
                count += len(days)
            except (ValueError, sqlite3.IntegrityError) as exc:
                raise ValueError(f"{path.name}:{line}: {exc}") from exc
        if not count:
            raise ValueError("no sales")
        return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("--split", choices=["validation", "evaluation"], default="validation")
    args = parser.parse_args()
    print(f"Imported {import_m5(args.folder, args.database, args.split)} daily sales rows.")
