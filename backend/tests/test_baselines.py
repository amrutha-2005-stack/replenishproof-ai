import csv
import io
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from backend.app import baselines as b


def test_preceding_windows_and_warmup():
    units = list(range(1, 31))
    flags = [0] * 27 + [1, 0, 0]
    row = b.features(units, flags, 29)
    assert [row[f"lag_{k}"] for k in (1, 7, 14, 28)] == [28, 22, 15, 1]
    assert row["mean_7"] == 25
    assert row["mean_28"] == 14.5
    assert row["last_price_missing"] == 1
    units[28:] = [999, 999]
    assert b.features(units, flags, 29) == row
    assert b.features(units, flags, 1)["last_price_missing"] is None
    assert b.features(units, flags, 7)["mean_7"] is None
    assert b.features(units, flags, 28)["mean_28"] is None


def test_cutoff_and_four_week_forecasts():
    assert b.split(1) == b.split(1913) == "development"
    assert b.split(1914) == b.split(1941) == "holdout"
    for day in (0, 1942):
        with pytest.raises(ValueError):
            b.split(day)
    units = list(range(1, 1914))
    assert b.forecast(units) == {"naive": [1913]*28,
                                 "seasonal_naive": list(range(1907, 1914))*4}
    with pytest.raises(ValueError):
        b.forecast(units + [999])
    flags = [0]*1913
    assert b.features(units, flags, 1914)["mean_7"] == 1910
    later = b.features(units, flags, 1915)
    assert later["mean_7"] is later["mean_28"] is later["lag_1"] is None
    assert later["lag_7"] == 1908
    assert b.features(units, flags, 1941)["lag_28"] == 1913


def test_errors():
    assert b.metrics([0, 4], [0, 2]) == {
        "MAE": 1, "RMSE": pytest.approx(2**0.5), "WAPE_pct": 50}
    assert b.metrics([0], [1])["WAPE_pct"] is None
    assert b.metrics([0], [0])["WAPE_pct"] is None


def test_series_isolation_and_unseen_labels(monkeypatch, tmp_path):
    monkeypatch.setattr(b, "CUTOFF", 28)
    schema = Path(__file__).parents[1] / "app/data/schema.sql"
    selected = [("A", 1), ("B", 2)]
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(schema.read_text(encoding="utf-8"))
        calendar_file = tmp_path / "calendar.csv"
        with calendar_file.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["d", "date", *b.EVENTS])
            for d in range(1, 57):
                stamp = (b.date(2020, 1, 1) + b.timedelta(days=d-1)).isoformat()
                db.execute("INSERT INTO calendar VALUES (?,?,?)", (d, stamp, (d-1)//7+1))
                writer.writerow([f"d_{d}", stamp, "Festival" if d == 29 else "", "", "", ""])
        for item, key in selected:
            db.execute("INSERT INTO series VALUES (?,?,?,?,?,?,?)",
                       (key, item, b.STORE, item, "D", "C", "S"))
            db.executemany("INSERT INTO sales VALUES (?,?,?)",
                           [(key, d, key*10) for d in range(1, 57)])
        db.execute("INSERT INTO prices VALUES ('CA_1','A',4,200)")
        calendar = b.calendar_features(db, calendar_file)
        assert calendar[29]["weekday"] == 2 and calendar[29]["month"] == 1
        assert calendar[29]["event_name_1"] == "Festival"
        before = io.StringIO()
        forecasts = b.generate(db, calendar, selected, before)
        rows = list(csv.DictReader(io.StringIO(before.getvalue())))
        assert rows[28]["last_price_missing"] == "0"
        assert rows[56]["lag_1"] == ""
        assert rows[84]["last_price_missing"] == "1"
        assert forecasts[1]["naive"] == [10]*28
        assert forecasts[2]["seasonal_naive"] == [20]*28
        db.execute("UPDATE sales SET units=999 WHERE day>28")
        db.execute("INSERT INTO prices VALUES ('CA_1','B',5,300)")
        after = io.StringIO()
        assert b.generate(db, calendar, selected, after) == forecasts
        assert before.getvalue() == after.getvalue()
        assert b.evaluate(db, selected, forecasts, io.StringIO())["naive"]["MAE"] == 984
        db.execute("DELETE FROM sales WHERE day=3")
        with pytest.raises(ValueError, match="Missing sales"):
            b.history(db, b.STORE, "A", 1)
