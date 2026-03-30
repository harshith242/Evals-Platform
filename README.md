# Evals Platform (Temporal PoC)

**An orchestration layer for running resilient evaluations across datasets, models, and tools.**

The Evals Platform coordinates prompts, model calls, and results to help developers quickly build, run, and audit LLM evaluation workflows. By leveraging Temporal under the hood, it ensures that long-running evaluations are resilient, resumable, and easily observable.

> **Note:** This project is currently a Proof of Concept (PoC) and is configured to run **entirely locally**. It relies on local instances of Temporal, SQLite, and Ollama.

---

## Core Functionality

* **Dataset Management:** Upload and manage evaluation datasets via JSONL.
* **Workflow Orchestration:** Powered by Temporal, ensuring resilient execution of model calls, automatic retries, and graceful cancellations.
* **Tool Registry:** Register custom Python scripts or Webhooks that the LLM can use during evaluation loops.
* **Multiple Evaluation Types:** Supports `exact_match`, `semantic_match`, and `llm_judge` (using a secondary model to grade outputs).
* **Prompt Optimization:** Built-in workflows to analyze failed runs and generate improved prompt templates.
* **Rich Analytics Dashboard:** A Streamlit UI to track active runs, compare metrics between prompt iterations, and inspect trace logs.

---

## Getting Started (Local Development)

Follow these steps to spin up the entire stack on your local machine.

### 1. Prerequisites
* **Python 3.9+**
* **[Temporal CLI](https://learn.temporal.io/getting_started/python/dev_environment/)** (for the local Temporal dev server)
* **[Ollama](https://ollama.com/)** (for local model inference)

### 2. Installation
Clone the repository and set up your virtual environment:
```bash
git clone [https://github.com/YOUR_USERNAME/evals-platform.git](https://github.com/YOUR_USERNAME/evals-platform.git)
cd evals-platform

python3 -m venv .venv
source .venv/bin/activate  # On Windows use: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Run the Stack
You will need multiple terminal windows (or a multiplexer like tmux) to run the various services.

**Terminal 1: Temporal Dev Server**
```bash
temporal server start-dev
```

**Terminal 2: Ollama (Model Server)**
```bash
ollama serve
# Open another tab and pull a model if you haven't yet:
# ollama pull ministral-3:14b
```

**Terminal 3: FastAPI Backend**
```bash
source .venv/bin/activate
uvicorn api.main:app --reload --port 8000
```

**Terminal 4: Temporal Worker**
```bash
source .venv/bin/activate
python -m workers.worker_main
```

**Terminal 5: Streamlit UI**
```bash
source .venv/bin/activate
streamlit run ui/app.py --server.port 8501
```

Once everything is running, open your browser to `http://localhost:8501` to access the Evals Platform UI.

---

## API Overview

If you prefer to interact with the platform programmatically, the FastAPI backend provides several key endpoints:

* `POST /datasets/upload`: Upload JSONL datasets.
* `POST /runs`: Create and queue a new evaluation run.
* `GET /runs/{run_id}/progress`: Get live progress (backed by Temporal queries).
* `DELETE /runs/{run_id}`: Send a graceful cancellation signal to a running workflow.
* `GET /results?run_id=...`: Retrieve itemized outputs for a specific run.
* `GET /metrics/{run_id}`: Retrieve aggregate metrics (Accuracy, Pass Rate, Avg Score).
* `POST /tools`: Register a new tool (Python or Webhook).
* `POST /runs/{run_id}/optimize`: Trigger a prompt optimization workflow based on a previous run.
* `POST /schedules`: Create a recurring run schedule *(API only, no UI implementation yet)*.

### Run Config Example
When creating a run via `POST /runs`, you can pass optional controls under the `config` object:

```json
{
  "dataset_id": "dataset-uuid",
  "model_name": "ministral-3:14b",
  "eval_type": "exact_match",
  "prompt_template": "Answer the question: {{input}}",
  "config": {
    "tool_ids": ["tool-uuid-1", "tool-uuid-2"],
    "max_iterations": 5
  }
}
```
* `config.tool_ids`: A list of registered tool IDs to make available to the model.
* `config.max_iterations`: The maximum number of assistant/tool ping-pong iterations allowed per dataset item.

---

## Screenshots
![Dashboard Overview](./demo_files/1.png)
![Evaluation Results](./demo_files/2.png)
![Prompt Optimization](./demo_files/3.png)
