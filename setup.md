# Setup and local development

This project is a Python + FastAPI application with a static HTML/CSS/JavaScript frontend. Basic static analysis, dataset profiling, repair review, reporting, and local evidence-grounded AI assistance work without external services or Docker.

## Prerequisites

- Python 3.11 or newer
- A local Python virtual environment named `venv`
- Optional: Docker for isolated experiment execution
- Optional: a Hugging Face API token (`CODETRACE_HF_API_TOKEN` or `HF_TOKEN`) for external AI model inference

## Installation

Create the virtual environment and install dependencies:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS/Linux, activate with `source venv/bin/activate`.

## Environment configuration

Copy `.env.example` to `.env` and adjust settings if needed:

```powershell
Copy-Item .env.example .env
```

Important environment variables:

- `CODETRACE_DATA_DIR`: SQLite and artifact directory (defaults to `~/.codetrace`)
- `CODETRACE_MAX_UPLOAD_SIZE_BYTES`: upload limit in bytes (default `10485760` = 10 MiB)
- `CODETRACE_EXECUTION_IMAGE`: pinned Docker image tag for isolated notebook runs (default `codetrace-notebook-runner:1.0.0`)
- `CODETRACE_AI_ENABLED`: `true` or `false` (default `true`)
- `CODETRACE_AI_PROVIDER`: `huggingface` (default), `openai_compatible`, or `disabled`
- `CODETRACE_HF_MODEL`: Hugging Face instruction model ID (default `Qwen/Qwen2.5-Coder-7B-Instruct`)
- `CODETRACE_HF_API_URL`: inference endpoint URL (default `https://router.huggingface.co/v1/chat/completions`)
- `CODETRACE_HF_API_TOKEN`: optional Hugging Face token (never commit `.env` or tokens)
- `CODETRACE_AI_ALLOW_EXTERNAL`: default `false` (requires explicit user opt-in in the UI)

If no Hugging Face token is configured, or if external inference is unavailable or unconfirmed, CodeTrace automatically uses its local evidence-grounded fallback mode.

## Run the backend

```powershell
.\venv\Scripts\uvicorn.exe backend.app.main:app --reload
```

The API is available at `http://127.0.0.1:8000` (interactive OpenAPI docs at `http://127.0.0.1:8000/docs`).

## Run the frontend

Serve the static frontend on port `5500`:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://127.0.0.1:5500` in your browser.

## Optional Docker execution

Docker is required only for explicit isolated notebook runs in **Experiments**. If Docker or the runner image is unavailable, execution returns an explicit `unavailable` status rather than executing notebook code on the API host.

Build the pinned runner image from the repository root:

```powershell
docker build -t codetrace-notebook-runner:1.0.0 backend/execution
$env:CODETRACE_EXECUTION_IMAGE = "codetrace-notebook-runner:1.0.0"
.\venv\Scripts\uvicorn.exe backend.app.main:app --reload
```

The container runs as a non-root user with networking disabled (`--network none`), read-only root filesystem, capability drops, memory/CPU/process/output limits, and per-run timeouts. To allow additional Python packages inside runs, pin exact package versions in `backend/execution/Dockerfile` and rebuild the image.

## Synthetic benchmark

Run the synthetic benchmark evaluator from the repository root:

```powershell
.\venv\Scripts\python.exe -m backend.app.services.benchmark_evaluator --output-dir benchmark-results
```

This writes `benchmark-results/benchmark_results.json` and `benchmark-results/benchmark_report.md`. Fixture metrics measure behavior on synthetic examples only and are not real-world performance estimates.

## Test suite verification

Run the complete test suite:

```powershell
.\venv\Scripts\pytest.exe tests -q
```

If running in a restricted directory environment where `~/.codetrace` is not writable, set `CODETRACE_DATA_DIR` to a writable folder first (e.g. `$env:CODETRACE_DATA_DIR = ".pytest_cache/codetrace_data"`).

## Troubleshooting

### API health indicator stays red/amber
- Confirm the backend is running on `http://127.0.0.1:8000`.
- Check `GET http://127.0.0.1:8000/api/health`.
- Confirm the frontend is served from a recognized origin such as `http://127.0.0.1:5500` or `http://localhost:5500`.

### Notebook or CSV upload fails
- Verify the notebook is valid UTF-8 `.ipynb` JSON (`nbformat` v4).
- Verify the CSV uses UTF-8 encoding with unique, non-empty headers.
- Verify file sizes are within `CODETRACE_MAX_UPLOAD_SIZE_BYTES`.

### Docker execution reports unavailable
- Confirm Docker Desktop/Engine is running.
- Confirm `docker image inspect codetrace-notebook-runner:1.0.0` succeeds.

### Hugging Face AI inference falls back to local mode
- Check that `CODETRACE_HF_API_TOKEN` (or `HF_TOKEN`) is set in `.env` or environment variables.
- Ensure the **"Allow external Hugging Face inference"** opt-in checkbox is enabled in the AI Assistant panel if external calls are desired.
