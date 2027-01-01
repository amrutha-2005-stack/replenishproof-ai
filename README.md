# ReplenishProof AI

ReplenishProof AI is an open-source project for industrial inventory planning.
Its goal is to help planners decide what to reorder, when, and why.

## Problem statement

Demand changes and supplier delays can leave a factory short of critical
parts. Ordering extra stock ties up cash and storage space. Planners need
to compare scenarios and check the assumptions behind each recommendation.

## API health

The API runs independently of the offline data import.
GET `/api/health` returns HTTP 200 and `{"status":"ok"}` when the API
responds. This checks the process only.

## Proposed architecture and technology stack

Today, Uvicorn serves a Python FastAPI application. The application mounts
a router under `/api`. pytest and HTTPX test it in memory.

The proposed workflow for later development is:

1. A browser interface sends planning requests to FastAPI.
2. SQLite stores demand, inventory and supplier records.
3. pandas prepares data and scikit-learn forecasts demand.
4. SimPy models disruptions and SciPy estimates reorder quantities.
5. A verification step checks stock balances and constraints, then records
   assumptions and evidence for human review.

The data importer uses Python CSV and SQLite. Planning and simulation remain proposals. The API runs a single local server
on CPU and needs no GPU, containers, cloud account or paid services.

## Run on Windows

Use Python 3.13. Open PowerShell in the folder containing this README.
Create an isolated Python environment once and install the packages:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the server from the same folder:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app
```

Open [health](http://127.0.0.1:8000/api/health) or the interactive
[API docs](http://127.0.0.1:8000/docs). Press Ctrl+C to stop the server.

No activation or configuration is required. `.env.example` lists optional
server settings. Uvicorn reads these from the shell. It does not load this
file automatically. To change the port, run `$env:UVICORN_PORT = "8001"`
before starting the server and use port 8001 in the links.

## Run tests

The server can be stopped. From the project folder run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover API health, synthetic imports, rollback and crash test inputs.

## Day 2 - offline M5 import

Use the [M5 data files](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data).
After downloading, extract calendar.csv, sell_prices.csv and one sales_train
CSV into the ignored data/raw folder at the project root. From PowerShell
choose one command matching your file. Each split needs its own new database.

```powershell
.\.venv\Scripts\python.exe -m backend.app.data.import_m5 data/raw data/validation.sqlite3
.\.venv\Scripts\python.exe -m backend.app.data.import_m5 data/raw data/evaluation.sqlite3 --split evaluation
```

The importer reads one CSV record at a time. SQLite stores calendar dates,
store-item series, weekly prices in cents and daily unit sales. The daily_sales
view matches prices by store, item and week. Zero sales are preserved and
an unmatched price is NULL. Inspect missing prices before using the data.
Extra calendar dates and price records are allowed. Events and SNAP fields
are not imported. The importer checks structure and values, not whether a
file contains the entire competition dataset.

Malformed records or duplicate keys roll back the transaction. An empty
database file may remain after failure and can be reused. A populated import
is protected against accidental reimport. Allow disk space for the expanded
daily data. Only tiny synthetic fixtures have been tested.

## AI Decision Crash Test - design only

backend/app/crash_test.py defines the inputs and output of a future evaluator.
Compare the same proposed order under a baseline Scenario() and each stress
case, then compare unmet units, overspending in cents and reasons.

| Stress | Scenario input | Example assumption |
| --- | --- | --- |
| Demand spike | demand_percent | 150 means 1.5 times baseline demand |
| Supplier delay | extra_lead_days | 2 adds two days |
| Inventory error | actual_minus_reported_units | -4 means four fewer units on hand |
| Budget constraint | budget_cap_cents | 200 caps spending at two dollars |

These are illustrative inputs. Recorded sales may understate demand during
stockouts. Retail selling price is not procurement cost. Supply the demand
plan, stock, lead time, costs and budget separately. No model, simulator
or decision endpoint is implemented.

## Day 3 - exploratory analysis

Open [the offline data quality report](reports/day3.html) locally, or regenerate
its six charts from the project root with the following PowerShell command.

```powershell
.\.venv\Scripts\python.exe -m backend.app.eda
```

The script opens data/processed/evaluation.sqlite3 read-only. Validation
overlaps this history and is excluded. Within CA_1 it sorts 3,049 item IDs
by SHA-256 of the UTF-8 ID and takes the first 30. The sales primary key
lets it fetch one product at a time. Only daily and product summaries are
retained. The two product charts list every selected ID.

### Findings for CA_1 only

From 2011-01-29 through 2016-05-22, all 30 series cover 1,941 consecutive
dates. Across 58,230 product-days there were 51,367 units sold and 37,210
zero-sales observations. FOODS_3_163 led with 6,619 units. Recorded sales
cannot measure demand lost to stockouts.

All 9,982 missing daily prices (17.14%) preceded the respective product's
first recorded price. None coincided with positive sales. We found no
internal gaps or trailing missing prices. A weekly price can be absent
because an item was listed later or records are incomplete. These data
cannot confirm which. Keep prices NULL and preserve zero sales separately.

Rates below divide sales on priced days by priced product-days
in each group (48,248 overall), including days with no sales. Changes in
which items have prices can affect comparisons.

- Annual rates fell from 1.251 in 2012 to 1.074 in 2013 and 0.897 in 2014,
  then recovered to 1.015 in 2015. The outer years are partial.
- Sunday led at 1.425 units per priced product-day, followed by Saturday
  at 1.380. Thursday was lowest at 0.825.
- Pooling complete years 2012-2015, August averaged 1.131 and March 0.988.
  The seasonal spread was smaller than the weekday spread. These are
  descriptive patterns for this sample, not forecasts.

## Day 4 - features and fixed-origin sales forecasts

Run from the repository root after Day 2. Keep data/raw/calendar.csv for
the two event name/type pairs, which the SQLite import omits.

```powershell
.\.venv\Scripts\python.exe -m backend.app.baselines
.\.venv\Scripts\python.exe -m pytest -q -W error
```

The first command regenerates two ignored files under data/processed/day4/.
It opens evaluation.sqlite3 read-only and reuses the Day 3 CA_1 sampler.
It processes one series at a time and never combines splits.

- features.csv contains 57,390 development rows (d_1 through d_1913) and
  840 holdout rows (d_1914 through d_1941). There are no target sales in
  this file. Use store, item and day as keys. The split column is metadata.
- evaluation.csv contains holdout actuals and both forecasts for scoring
  only. Keep this file out of feature generation.

For each target day, origin_day is the preceding day capped at d_1913
(2016-04-24). Day zero means no history. Sales lags refer to exactly 1,
7, 14 and 28 days before the target. Means require all 7 or 28 preceding
days. Empty cells indicate insufficient or unavailable history. For example,
d_1915 has no lag_1 or rolling means because d_1914 is held out.
Recorded zeros count. Missing sales rows stop the run.

Calendar dates are checked against SQLite. Features include year, month,
weekday (Monday = 0), and scheduled events from both calendar slots.
Blank events mean no entry. last_price_missing is 1 when the most recent
observable day lacks a weekly price, 0 when priced and blank without history.
It stays fixed during evaluation. No price or sales values are imputed.

### Measured results, April 25 through May 22, 2016

Both methods use sales history alone. All 28 predictions per product are
fixed before reading actuals. Naive repeats d_1913. Seasonal naive repeats
d_1907 through d_1913 four times. Neither method updates during the holdout.

| Forecast | MAE (units) | RMSE (units) | WAPE |
| --- | ---: | ---: | ---: |
| Naive | 1.5417 | 3.0560 | 134.76% |
| Seasonal naive | 1.1440 | 2.0374 | 100.00% |

Across 840 product-days, actual sales totaled 961 units. Absolute errors
summed to 1,295 and 961 units respectively. MAE averages absolute errors.
RMSE takes the square root of mean squared errors, giving larger misses more
weight. WAPE divides total absolute error by total absolute actual sales
and multiplies by 100. Zero total volume returns None (undefined).
Seasonal naive performed better on this sample, but its total absolute
error still equaled the entire observed volume. Reserve this period for
reporting and use earlier development windows for future tuning.
