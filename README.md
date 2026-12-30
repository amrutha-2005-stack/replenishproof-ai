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
