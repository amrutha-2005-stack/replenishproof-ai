"""Read-only, single-store exploratory analysis. Run from the repository root."""
import hashlib
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, timedelta
from html import escape
from pathlib import Path

DATABASE = Path("data/processed/evaluation.sqlite3")
STORE = "CA_1"


def sample(db, store, size):
    items = db.execute("SELECT item, series_id FROM series WHERE store=?", (store,))
    ranked = sorted(items, key=lambda r: hashlib.sha256(r[0].encode()).digest())
    if len(ranked) < size:
        raise ValueError("Not enough products")
    return ranked[:size]


QUERY = """
SELECT c.sale_date, a.units, p.cents
FROM sales a JOIN calendar c ON c.day=a.day
LEFT JOIN prices p ON p.store=? AND p.item=? AND p.week=c.week
WHERE a.series_id=? ORDER BY a.day
"""


def analyze(db, store=STORE, size=30):
    daily = defaultdict(Counter)
    products = {}
    dates = None
    for item, key in sample(db, store, size):
        rows = list(db.execute(QUERY, (store, item, key)))
        observed = [date.fromisoformat(r[0]) for r in rows]
        if not observed or any(b - a != timedelta(days=1) for a, b in zip(observed, observed[1:])):
            raise ValueError(f"Missing or unordered dates for {item}")
        if dates is not None and dates != observed:
            raise ValueError("Products have different date ranges")
        dates = observed
        priced = [i for i, row in enumerate(rows) if row[2] is not None]
        stats = products[item] = Counter()
        for i, (_, units, price) in enumerate(rows):
            values = Counter(units=units, days=1, zero=int(units == 0))
            if price is None:
                if not priced:
                    reason = "never"
                elif i < priced[0]:
                    reason = "before"
                elif i > priced[-1]:
                    reason = "after"
                else:
                    reason = "gap"
                values.update({reason: 1, "missing": 1, "positive": int(units > 0)})
            else:
                values.update(priced=1, priced_units=units)
            stats.update(values)
            daily[dates[i]].update(values)
    return daily, products


def group(daily, key):
    groups = defaultdict(Counter)
    for day, values in daily.items():
        groups[key(day)].update(values)
    return dict(sorted(groups.items()))


def rate(stats):
    return stats["priced_units"] / stats["priced"] if stats["priced"] else None


def bars(title, values, color="#126c69"):
    maximum = max((x or 0 for x in values.values()), default=0) or 1
    rows = []
    for label, value in values.items():
        width = (value or 0) * 100 / maximum
        number = "n/a" if value is None else f"{value:,.3f}" if isinstance(value, float) else f"{value:,}"
        rows.append(f'<div class="row"><span>{escape(str(label))}</span>'
                    f'<div><i style="width:{width:.3f}%;background:{color}"></i></div>'
                    f'<b>{number}</b></div>')
    return f"<section><h2>{title}</h2>{''.join(rows)}</section>"


def report(daily, products):
    total = sum(products.values(), Counter())
    years = group(daily, lambda d: d.year)
    full = {y for y in years if date(y, 1, 1) in daily and date(y, 12, 31) in daily}
    months = group({d: v for d, v in daily.items() if d.year in full}, lambda d: d.month)
    if not months:
        raise ValueError("Seasonality needs a complete calendar year")
    weeks = group(daily, lambda d: d.weekday())
    monthly = group(daily, lambda d: d.strftime("%Y-%m"))
    ordered = sorted(products, key=lambda k: (-products[k]["units"], k))
    first, last = min(daily), max(daily)
    summary = (
        f"{STORE} | {len(products)} products | {first} to {last} | {len(daily):,} days\n"
        f"{total['days']:,} product-days, {total['units']:,} units, {total['zero']:,} zero-sales days.\n"
        f"Missing prices: {total['missing']:,} ({total['missing']/total['days']:.2%}). "
        f"Before first price: {total['before']:,}. Internal gaps: {total['gap']:,}. "
        f"After last: {total['after']:,}. Never priced: {total['never']:,}. "
        f"Missing with sales: {total['positive']:,}.\n"
        f"Top product: {ordered[0]} ({products[ordered[0]]['units']:,} units)."
    )
    weekdays = dict(zip("Mon Tue Wed Thu Fri Sat Sun".split(), map(rate, weeks.values())))
    seasonal = dict(zip("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), map(rate, months.values())))
    print(summary, weekdays, seasonal, {k: rate(v) for k, v in years.items()}, sep="\n")
    charts = [
        bars("Weekday pattern", weekdays),
        bars(f"Seasonality | {min(full)} to {max(full)}", seasonal),
        bars("Units sold by product", {k: products[k]["units"] for k in ordered}),
        bars("Days without a price", {k: products[k]["missing"] for k in ordered}, "#b75324"),
        bars("Monthly trend | units per priced product-day", {k: rate(v) for k,v in monthly.items()}),
        bars("Price coverage | % of product-days",
             {k: 100*v["priced"]/v["days"] for k,v in monthly.items()}, "#365faa"),
    ]
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReplenishProof | CA_1 data quality</title>
<style>
body{margin:auto;max-width:1180px;padding:3%;background:#f2f5f6;color:#173043;font:16px/1.5 sans-serif}
header,section{background:white;padding:20px;border-radius:12px}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr));gap:16px}
h2{font-size:18px;margin-top:0}.row{display:grid;grid-template-columns:132px 1fr 70px;
align-items:center;font:13px/2 monospace}.row div{background:#eef2f4}i{display:block;height:12px}
b{text-align:right}small{color:#126c69;letter-spacing:2px}
</style><header><small>REPLENISHPROOF / M5 EVALUATION</small><h1>Sales and data quality</h1>""" + (
        escape(summary).replace("\n", "<br>") +
        """<p>Selection: first 30 item IDs ranked by SHA-256 within CA_1. All selected
series have matching, consecutive dates. Each weekly price covers multiple daily rows.
A missing match before the first observed price may reflect a later listing or incomplete
records. It does not establish a launch date, free goods or a stockout.</p></header>
<p>Weekday, seasonal and monthly rates divide units sold on priced days by priced
product-days, including zero sales. Product totals include all days. Sales can understate
demand. Changing assortment can affect rates. First and last months are partial.
Each chart has its own scale.</p><main>""" + "".join(charts) + "</main></html>"
    )


if __name__ == "__main__":
    with closing(sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        html = report(*analyze(db))
    target = Path("reports/day3.html")
    target.parent.mkdir(exist_ok=True)
    target.write_text(html, encoding="utf-8")
