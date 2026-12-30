import sqlite3
from contextlib import closing

import pytest

from backend.app.crash_test import Decision, Scenario
from backend.app.data.import_m5 import import_m5


@pytest.fixture
def sample(tmp_path):
    files = {
        "calendar.csv": "d,date,wm_yr_wk\nd_1,2024-01-06,101\nd_2,2024-01-07,102\n",
        "sell_prices.csv": "store_id,item_id,wm_yr_wk,sell_price\nS,A,101,2.05\nS,A,102,3\n",
        "sales_train_validation.csv": (
            "id,item_id,dept_id,cat_id,store_id,state_id,d_1,d_2\n"
            "one,A,D,C,S,X,0,4\ntwo,A,D,C,T,X,2,1\n"
        ),
    }
    for name, content in files.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    return tmp_path, tmp_path / "sample.sqlite3"


@pytest.mark.parametrize("split", ["validation", "evaluation"])
def test_daily_sales(sample, split):
    folder, db = sample
    if split == "evaluation":
        (folder / "sales_train_validation.csv").rename(folder / "sales_train_evaluation.csv")
    assert import_m5(folder, db, split) == 4
    with pytest.raises(ValueError, match="already imported"):
        import_m5(folder, db, split)
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT * FROM daily_sales ORDER BY store, sale_date").fetchall() == [
            ("S", "A", "2024-01-06", 0, 205),
            ("S", "A", "2024-01-07", 4, 300),
            ("T", "A", "2024-01-06", 2, None),
            ("T", "A", "2024-01-07", 1, None),
        ]
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize("name,old,new", [
    ("calendar", "01-07", "01-09"),
    ("calendar", "01-07", "02-31"),
    ("calendar", "d_2", "d_1"),
    ("sell_prices", "2.05", "2.056"),
    ("sell_prices", "102", "101"),
    ("sell_prices", "sell_price", "price"),
    ("sales_train_validation", "d_2", "d_3"),
    ("sales_train_validation", "2,1", "2,-1"),
    ("sales_train_validation", "2,1", "2,"),
    ("sales_train_validation", "T,X", "S,X"),
    ("sales_train_validation", "T,X", ",X"),
])
def test_bad_import_rolls_back(sample, name, old, new):
    folder, db = sample
    path = folder / f"{name}.csv"
    original = path.read_text()
    path.write_text(original.replace(old, new))
    with pytest.raises(ValueError, match=name):
        import_m5(folder, db)
    with closing(sqlite3.connect(db)) as conn:
        assert not conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    path.write_text(original)
    assert import_m5(folder, db) == 4


def test_crash_test_inputs():
    decision = Decision("S", "A", 3, 100, 10, 2, 500, (2, 3))
    baseline = Scenario()
    stress = Scenario(150, 2, -4, 200)
    assert baseline == Scenario(100, 0, 0, None)
    assert decision.reported_stock + stress.actual_minus_reported_units == 6
    assert decision.reported_stock == 10
