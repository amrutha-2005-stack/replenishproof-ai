import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pytest

from backend.app.eda import analyze, group, rate, report, sample


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        schema = Path(__file__).parents[1] / "app/data/schema.sql"
        conn.executescript(schema.read_text(encoding="utf-8"))
        for key, store in enumerate(("CA_1", "CA_1", "TX_1"), 1):
            conn.execute("INSERT INTO series VALUES (?,?,?,?,?,?,?)",
                         (key, str(key), store, str(key), "D", "C", "S"))
        for n in range(365):
            day = (date(2023, 1, 1) + timedelta(days=n)).isoformat()
            conn.execute("INSERT INTO calendar VALUES (?,?,?)", (n+1, day, n//7+1))
            for key in (1, 2):
                conn.execute("INSERT INTO sales VALUES (?,?,?)", (key, n+1, int(n == 14)))
        for week in (2, 4):
            conn.execute("INSERT INTO prices VALUES ('CA_1','1',?,150)", (week,))
        yield conn


def test_sample_is_stable_and_store_specific(db):
    assert sample(db, "CA_1", 1) == sample(db, "CA_1", 2)[:1]
    assert {s[0] for s in sample(db, "CA_1", 2)} == {"1", "2"}
    with pytest.raises(ValueError):
        sample(db, "CA_1", 3)


def test_missing_price_positions_and_positive_sales(db):
    daily, products = analyze(db, size=2)
    item = products["1"]
    assert (item["before"], item["gap"], item["after"]) == (7, 7, 337)
    assert item["positive"] == 1
    assert products["2"]["never"] == 365
    assert rate(products["2"]) is None
    assert rate(item) == 0
    assert group(daily, lambda d: d.month)[1]["units"] == 2
    assert report(daily, products).count("<section>") == 6


def test_missing_sales_day_is_detected(db):
    db.execute("DELETE FROM sales WHERE series_id=1 AND day=50")
    with pytest.raises(ValueError, match="dates"):
        analyze(db, size=2)
