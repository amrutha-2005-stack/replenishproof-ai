# ReplenishProof AI

ReplenishProof AI is an open-source project for industrial inventory planning.
Its goal is to help planners decide what to reorder, when, and why.

## Problem statement

Demand changes and supplier delays can leave a factory short of critical
parts. Ordering extra stock ties up cash and storage space. Planners need
to compare scenarios and check the assumptions behind each recommendation.

## Day 1 scope

Only the FastAPI service and its health check are implemented.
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

These future components are proposals only. Day 1 runs a single local server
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

The tests check the exact JSON response and confirm that POST is rejected.
