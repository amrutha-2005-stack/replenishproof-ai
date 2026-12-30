"""Validate M5 CSV records before storing them."""
import csv
import re
from datetime import date
from decimal import Decimal


def records(path, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        missing = set(required.split()) - set(fields)
        if missing or not fields or len(fields) != len(set(fields)) or "" in fields:
            raise ValueError(f"{path.name}: invalid header, missing {sorted(missing)}")
        seen = False
        for row in reader:
            seen = True
            try:
                if None in row or None in row.values():
                    raise ValueError("wrong field count")
                for key in required.split():
                    row[key] = row[key].strip()
                    if not row[key]:
                        raise ValueError(f"blank {key}")
                yield reader.line_num, row
            except ValueError as exc:
                raise ValueError(f"{path.name}:{reader.line_num}: {exc}") from exc
        if not seen:
            raise ValueError(f"{path.name}: no data")


def integer(value, field, minimum=0):
    if not re.fullmatch(r"[0-9]{1,18}", value) or int(value) < minimum:
        raise ValueError(f"invalid {field}: {value!r}")
    return int(value)


def calendar_row(row):
    day = row["d"]
    if not re.fullmatch(r"d_[1-9][0-9]*", day):
        raise ValueError(f"invalid day {day}")
    parsed = date.fromisoformat(row["date"])
    if parsed.isoformat() != row["date"]:
        raise ValueError("expected YYYY-MM-DD")
    return integer(day[2:], "day", 1), parsed.isoformat(), integer(row["wm_yr_wk"], "week", 1)


def price_row(row):
    price = row["sell_price"]
    if not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,2})?", price) or Decimal(price) <= 0:
        raise ValueError(f"invalid sell_price: {price}")
    return (row["store_id"], row["item_id"], integer(row["wm_yr_wk"], "week", 1),
            int(Decimal(price) * 100))


def day_columns(row, calendar):
    days = [key for key in row if key.startswith("d_")]
    expected = [f"d_{n}" for n in range(1, len(days) + 1)]
    if not days or days != expected or not set(days) <= calendar:
        raise ValueError("expected consecutive sales days from d_1 covered by calendar")
    return days
