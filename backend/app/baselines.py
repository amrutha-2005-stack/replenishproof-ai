"""Day 4: fixed-origin features and two sales benchmarks."""
import csv
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from math import sqrt
from pathlib import Path

from .eda import DATABASE, STORE, sample

CUTOFF = 1913
HORIZON = 28
EVENTS = ("event_name_1", "event_type_1", "event_name_2", "event_type_2")
OUTPUT = Path("data/processed/day4")


def calendar_features(db, source):
    """Use published calendar entries, checking their dates against SQLite."""
    end = CUTOFF + HORIZON
    dates = dict(db.execute("SELECT day, sale_date FROM calendar WHERE day<=?", (end,)))
    result = {}
    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            day = int(row["d"].removeprefix("d_"))
            if day > end:
                continue
            stamp = date.fromisoformat(row["date"])
            if day in result or dates.get(day) != row["date"]:
                raise ValueError(f"Calendar mismatch at day {day}")
            result[day] = dict(date=row["date"], weekday=stamp.weekday(),
                               month=stamp.month, year=stamp.year,
                               **{key: row[key] or None for key in EVENTS})
    start = date.fromisoformat(dates[1])
    for day in range(1, end + 1):
        if day not in result or dates[day] != (start + timedelta(days=day-1)).isoformat():
            raise ValueError(f"Missing or nonconsecutive calendar day {day}")
    return result


def split(day):
    if not 1 <= day <= CUTOFF + HORIZON:
        raise ValueError("Outside the analysis window")
    return "development" if day <= CUTOFF else "holdout"


def history(db, store, item, key):
    """One series, ending at the forecast origin. Reject missing sales rows."""
    rows = db.execute("""
        SELECT a.day, a.units, p.cents IS NULL
        FROM sales a JOIN calendar c USING(day)
        JOIN series s ON s.series_id=a.series_id
        LEFT JOIN prices p ON p.store=s.store AND p.item=s.item AND p.week=c.week
        WHERE a.series_id=? AND s.store=? AND s.item=? AND a.day<=?
        ORDER BY a.day
    """, (key, store, item, CUTOFF))
    units, missing = [], []
    for day, value, flag in rows:
        if day != len(units) + 1 or value is None:
            raise ValueError(f"Missing sales for {store}/{item}")
        units.append(value)
        missing.append(flag)
    if len(units) != CUTOFF:
        raise ValueError(f"Incomplete history for {store}/{item}")
    return units, missing


def features(units, missing, day):
    """Use complete, target-relative windows only. Day numbers start at one."""
    origin = min(day - 1, CUTOFF)
    result = {"split": split(day), "origin_day": origin,
              "last_price_missing": missing[origin-1] if origin else None}
    for lag in (1, 7, 14, 28):
        source = day - lag
        result[f"lag_{lag}"] = units[source-1] if 1 <= source <= origin else None
    for width in (7, 28):
        available = day > width and day - 1 <= origin
        result[f"mean_{width}"] = sum(units[day-1-width:day-1]) / width if available else None
    return result


def forecast(units):
    """Freeze both predictions before any evaluation labels are fetched."""
    if len(units) != CUTOFF:
        raise ValueError("Expected exactly the development period")
    return {"naive": [units[-1]] * HORIZON,
            "seasonal_naive": [units[-7 + i % 7] for i in range(HORIZON)]}


def metrics(actual, predicted):
    if not actual or len(actual) != len(predicted):
        raise ValueError("Expected equal, nonempty sequences")
    errors = [abs(y - p) for y, p in zip(actual, predicted)]
    volume = sum(abs(y) for y in actual)
    return {"MAE": sum(errors) / len(errors),
            "RMSE": sqrt(sum(e*e for e in errors) / len(errors)),
            "WAPE_pct": 100 * sum(errors) / volume if volume else None}


def generate(db, calendar, selected, stream):
    """Stream features to CSV and keep only the small forecast arrays."""
    writer = None
    predictions = {}
    for item, key in selected:
        units, missing = history(db, STORE, item, key)
        predictions[key] = forecast(units)
        for day in range(1, CUTOFF + HORIZON + 1):
            row = dict(store=STORE, item=item, day=day, **calendar[day],
                       **features(units, missing, day))
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
    return predictions


def evaluate(db, selected, predictions, stream):
    """Read holdout labels only here and pool errors over all product-days."""
    writer = csv.writer(stream)
    writer.writerow(["store", "item", "day", "actual", "naive", "seasonal_naive"])
    actual = []
    pooled = {"naive": [], "seasonal_naive": []}
    for item, key in selected:
        labels = dict(db.execute(
            "SELECT day, units FROM sales WHERE series_id=? AND day BETWEEN ? AND ?",
            (key, CUTOFF+1, CUTOFF+HORIZON)))
        for i in range(HORIZON):
            day = CUTOFF + i + 1
            if labels.get(day) is None:
                raise ValueError(f"Missing holdout sales for {item} day {day}")
            actual.append(labels[day])
            for name in pooled:
                pooled[name].append(predictions[key][name][i])
            writer.writerow([STORE, item, day, labels[day], *(v[-1] for v in pooled.values())])
    print(f"{len(actual)} held-out observations, {sum(actual)} units")
    return {name: metrics(actual, values) for name, values in pooled.items()}


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        selected = sample(db, STORE, 30)
        calendar = calendar_features(db, Path("data/raw/calendar.csv"))
        with (OUTPUT / "features.csv").open("w", newline="", encoding="utf-8") as stream:
            predictions = generate(db, calendar, selected, stream)
        with (OUTPUT / "evaluation.csv").open("w", newline="", encoding="utf-8") as stream:
            scores = evaluate(db, selected, predictions, stream)
        for name, values in scores.items():
            print(name, values)


if __name__ == "__main__":
    main()
