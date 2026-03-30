# Evals Platform (Temporal PoC)


## Description
The Evals Platform is an orchestration layer for running evaluations across datasets, models and tools using Temporal. It coordinates prompts, model calls, and results to help developers quickly build, run, and audit evaluation workflows.

## Getting Started
- Prerequisites: Python 3.9+, SQLite (or your preferred DB).
- Install dependencies: see Getting Started section below.
- Environment: prepare a local DB and Temporal service if you want a full local run.

## Installation / Getting Started

- Virtualenv setup (local dev):
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```
- Run locally (docs below for API/UI):
  - API: `uvicorn api.main:app --reload --port 8000`
  - UI: `streamlit run ui/app.py --server.port 8501`

## Run Locally
1. Start Temporal dev server:
   - `temporal server start-dev`
2. Start Ollama (optional):
   - `ollama serve`
   - `ollama pull ministral-3:14b`
3. Start API:
   - `uvicorn api.main:app --reload --port 8000`
4. Start worker:
   - `python -m workers.worker_main`
5. Start UI:
   - `streamlit run ui/app.py --server.port 8501`

## Key Endpoints
- `POST /datasets/upload` JSONL upload
- `POST /runs` create eval run
- `GET /runs/{run_id}/progress` Temporal query-backed progress
- `DELETE /runs/{run_id}` graceful cancellation signal
- `GET /results?run_id=...` run outputs
- `GET /metrics/{run_id}` run aggregates
- `POST /tools` tool registry
- `POST /runs/{run_id}/optimize` prompt optimization workflow
- `POST /schedules` recurring run schedule. No UI implementation for this yet.

## Run Config Examples
Pass optional controls under `config` in `POST /runs`:
```json
{
  "dataset_id": "dataset-uuid",
  "model_name": "ministral-3:14b",
  "eval_type": "exact_match",
  "prompt_template": "",
  "config": {
    "tool_ids": ["tool-uuid-1", "tool-uuid-2"],
    "max_iterations": 5
  }
}
```
- `config.tool_ids`: list of tool IDs made available to the model
- `config.max_iterations`: max assistant/tool loop iterations per dataset item


## Screenshots
![Demo Screenshot 1](./demo_files/1.png)
![Demo Screenshot 2](./demo_files/2.png)
![Demo Screenshot 3](./demo_files/3.png)

