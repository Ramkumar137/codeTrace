# CodeTrace

CodeTrace is an evidence-grounded auditing and review environment for machine-learning Jupyter notebooks. It parses uploaded notebooks statically without executing untrusted code, profiles linked CSV datasets, reconstructs a source-linked pipeline dependency graph, detects supported data-leakage and evaluation risks, offers conservative human-approved repairs, runs explicit Docker-isolated paired experiments, verifies corrections independently, exports HTML/PDF/JSON evidence reports, and provides a controlled, evidence-grounded AI Assistant.

## The real-world problem

Data leakage and flawed evaluation protocols frequently inflate reported ML metrics and prevent models from generalizing in production or research settings. Examples include fitting scalers/imputers before train-test splitting, leaving target or post-outcome columns inside feature matrices, evaluating on training data, tuning iteratively on test-set results, splitting time-series randomly, or sharing individuals/entities across training and test partitions.

Because these issues often span multiple notebook cells and variable aliases, teams benefit from a workflow that traces operations to exact cells/lines, keeps findings grounded in evidence rather than guesswork, separates correction proposals from unreviewed auto-rewrites, and verifies fixes empirically.

## Who benefits

- **Data scientists & ML engineers** validating preprocessing order, split hygiene, and feature selection before publishing or deploying models.
- **ML reviewers & instructors** auditing student or team notebooks without executing untrusted code on their host machine.
- **Applied researchers** checking temporal forecasting assumptions, entity/group boundaries, and paired experiment comparability.
- **Audit & compliance reviewers** requiring exportable HTML, PDF, and JSON evidence trails with clear confidence, severity, and limitations.

## Complete application workflow

```mermaid
flowchart TD
    A[Upload .ipynb notebook + .csv dataset] --> B[Validate nbformat v4 & profile CSV]
    B --> C[Static AST analysis & variable lineage]
    C --> D[Build Pipeline Trace graph]
    D --> E[Run Leakage & Evaluation Audit]
    E --> F[Review findings & Proactive AI Recommendations]
    F --> G{Apply a repair?}
    G -->|Deterministic or AI-proposed| H[Preview diff & approve/reject]
    H -->|Approved| I[Generate separate corrected notebook]
    G -->|Manual| J[Continue with original notebook]
    I --> K[Explicitly run isolated Docker experiments]
    J --> K
    K --> L[Independent Repair Verification & Metric Comparison]
    L --> M[Export HTML, PDF & JSON Evidence Reports]
```

## Core workflow modules

### 1. Notebook analysis & CSV profiling
- Validates UTF-8 `.ipynb` (`nbformat` v4) files without executing code (`backend/app/services/notebook_parser.py`).
- Extracts imports, libraries, dataset loading references, ML operations, conditionals (`if`/`while`), and cell metadata (`notebook_analyzer.py`).
- Jointly profiles the uploaded CSV (`integrated_analysis.py`, `dataset_analyzer.py`) to summarize column types, missingness, duplicate rows, candidate entity identifiers, target distributions, and notebook-to-dataset filename/column linkage without exposing raw row records.

### 2. Pipeline Tracing
- Reconstructs a directed static dependency graph (`pipeline_trace.py`) from extracted operations (`dataset_loading`, `data_cleaning`, `missing_value_handling`, `data_encoding`, `data_scaling`, `feature_engineering`, `feature_selection`, `train_test_split`, `model_initialization`, `model_training`, `prediction`, `model_evaluation`, and `sklearn` Pipeline/ColumnTransformer compositions).
- Tracks top-level cross-cell assignments, aliases, and split partitions (`variable_lineage.py`).
- Links findings directly to source cells, lines, and graph nodes while marking unresolved variable inputs conservatively.

### 3. Leakage & Evaluation Audit
Deterministic source-level rules (`detection_engine.py`, `audit_analyzer.py`, `temporal_analyzer.py`, `dataset_overlap.py`, `experiment_tracker.py`) detect and classify patterns with separate `severity`, `confidence`, `evidence`, `recommendation`, and `limitations`:
- **Preprocessing leakage**: learned transformers (`StandardScaler`, `SimpleImputer`, `TfidfVectorizer`, etc.) fitted before splitting (`fit_transform` or `fit` -> `transform`) flowing into later splits.
- **Target leakage**: target column included in feature selection (`target_column_in_features`), target variable feeding derived features (`target_variable_in_features`), and low-confidence post-outcome feature name heuristics.
- **Test-set contamination & evaluation flaws**: model fitting on test-named variables (`test_data_used_for_fit`), evaluation on training-named variables (`evaluation_on_training_data`), test metrics driving conditional model selection (`test_metric_used_for_model_selection`), repeated test-set selection across persisted experiment history, and unstratified classifier splits.
- **Temporal leakage**: objective- and context-aware checks for random `train_test_split`, missing chronological ordering, negative future shifts (`shift(-k)`), centered rolling windows (`center=True`), rolling windows before partition, and `KFold`/`GroupKFold` under forecasting objectives.
- **Train/test overlap**: in-memory comparison of explicitly uploaded train/test CSVs (`POST /api/datasets/overlap`) checking exact-row duplicates and configured identifier/group overlap without retaining raw row values.

### 4. Repair Center
- Classifies every finding as `automatically_repairable`, `requires_manual_intervention`, or `not_repairable_with_available_evidence` (`repair_engine.py`).
- Deterministic templates rewrite only narrow, unambiguous patterns (e.g., splitting raw features before fitting a scaler, or removing a literal target column when safe).
- **Zero silent overwrites**: approved repairs generate a separate `*-repaired.ipynb` file in SQLite (`ExecutionStore`), preserving the original upload untouched.
- AI-assisted repair proposals pass through the same syntax (`ast`, `compile`), `nbformat` v4 validation, cell-scope, and static re-analysis gates (`validate_ai_cell_changes`, `generate_ai_corrected_notebook`).

### 5. Isolated Experiments
- Notebook execution runs **only when explicitly requested** via **Experiments** (`execution_manager.py`, `docker_runner.py`).
- Runs inside isolated containers (`codetrace-notebook-runner:1.0.0`, `backend/execution/Dockerfile` + `runner.py`) with `--network none`, non-root user `10001:10001`, read-only root filesystem, capability drops, bounded `/tmp` tmpfs, CPU/memory/process/output limits, and per-run timeouts.
- Only datasets explicitly attached by the user are mounted into `/input`; CodeTrace never falls back to running notebook code on the API host.
- Supports single runs, paired original/corrected runs, cancellation, SHA-256 artifact checksums, and explicit experiment-history tracking.

### 6. Repair Verification
- Independently inspects the original finding, approved cell edits, re-analyzed corrected notebook, original execution record, and corrected execution record (`verification_engine.py`).
- Reports explicit normalized verdicts: `verified`, `partially_verified`, `inconclusive`, or `failed` (alongside compatible legacy statuses).
- Keeps model metric comparison separate from repair verification, withholding deltas unless datasets, split configuration, models, random seeds, Python/package versions, and completed run statuses are comparable.
- **Never treats a passing execution alone as proof that leakage is removed.**

### 7. Evidence Reports
- Generates immutable point-in-time audit snapshots in **HTML**, **PDF** (ReportLab), and **JSON** (`report_service.py`), including redaction of common credential patterns (`api_key`, `Bearer`, `sk-...`, etc.).
- Unexecuted or unverified sections are explicitly marked `not_performed` rather than fabricated.

### 8. CodeTrace AI Agent
Integrated directly across all existing workspace sections (`backend/app/agents/`: `notebook_context_builder.py`, `agent_tools.py`, `ai_provider.py`, `ai_agent.py`, plus `backend/app/api/agent.py`):
- **Context Builder**: retrieves only task-relevant notebook cells, subgraph nodes/edges, findings, integrated dataset summaries, repairs, executions, and verification records, with secret redaction applied before any external call.
- **Controlled Tools (`CodeTraceToolset`)**: reuses existing parser, trace, detector, repair validator, execution store, and verification records rather than duplicating core engines.
- **Inference & Fallback**: configurable Hugging Face / OpenAI-compatible instruction model (`Qwen/Qwen2.5-Coder-7B-Instruct` default) with strict timeout, per-notebook rate limit, explicit user opt-in (`allow_external_inference`), JSON schema validation, hallucination filtering (verifying cell indices, finding IDs, and node IDs against actual stored records), and automatic local deterministic fallback if the provider is unconfigured, disabled, timed out, or returns malformed output.
- **Safety**: AI repair proposals always require human approval (`pending_approval` -> `approved` / `rejected`), run Repair Center validation gates before generation, never auto-execute generated code, and never claim a repair is verified before `verification_engine.py` confirms it.

## Technology architecture

- **Frontend**: Static HTML5, CSS3, and vanilla JavaScript (`frontend/`)
- **Backend**: Python 3.12 + FastAPI modular routers (`backend/app/api/`) and domain services (`backend/app/services/`)
- **Persistence**: SQLite (`~/.codetrace/executions.sqlite3` or `$CODETRACE_DATA_DIR/executions.sqlite3`)
- **Analysis & Parsing**: `nbformat`, Python `ast`
- **Reporting**: ReportLab (PDF), self-contained HTML/JSON
- **AI Inference**: `httpx` async client for Hugging Face Inference/Router API + local deterministic evidence fallback
- **Isolation**: Docker CLI (`backend/execution/Dockerfile`)

## Repository structure

```text
codeTrace/
├── backend/
│   ├── app/
│   │   ├── agents/              # AI Agent package (ai_agent, ai_provider, agent_tools, notebook_context_builder)
│   │   ├── api/                 # Modular FastAPI routers (health, notebooks, pipeline, audit, repairs, executions, experiments, verifications, reports, datasets, agent)
│   │   ├── models/              # Pydantic request/response schemas
│   │   ├── services/            # Static analysis, lineage, trace, detection, repair, Docker runner, verification, report, benchmark services
│   │   └── main.py              # FastAPI app entrypoint & router registration
│   └── execution/               # Isolated Docker runner Dockerfile & nbclient runner
├── frontend/
│   ├── css/style.css            # Light-theme CodeTrace UI stylesheet
│   ├── js/app.js                # Workspace navigation, SVG graph, interactive tools & AI assistant integration
│   └── index.html               # Single-page CodeTrace application shell
├── data/sample_datasets/        # Synthetic medical demo datasets & notebooks
├── testing/                     # Manual sample notebooks & split scripts
├── tests/
│   ├── fixtures/leakage_notebooks/  # 12 synthetic benchmark fixtures + manifest
│   └── test_*.py                # Automated pytest test suites
├── benchmark-results/           # Benchmark JSON & Markdown outputs
├── .env.example                 # Safe environment variable template
├── requirements.txt             # Pinned Python dependencies
├── setup.md                     # Installation & execution guide
├── completion.md                # Implemented functionality & test status record
└── README.md                    # Complete project documentation
```

## API overview

| Area | Endpoints |
| :--- | :--- |
| Health | `GET /`, `GET /api/health` |
| Notebooks | `POST /api/notebooks/upload`, `POST /api/analyze-integrated`, `POST /api/notebooks/parse`, `GET /api/notebooks/{id}/versions/{vid}/analysis` |
| Process APIs | `POST /api/pipeline/trace`, `POST /api/audit/detect` |
| Datasets | `POST /api/datasets/analyze`, `POST /api/datasets/overlap`, `POST /api/notebooks/{id}/datasets`, `GET /api/notebooks/{id}/datasets` |
| Repairs | `POST /api/notebooks/repairs/generate`, `POST /api/repairs/generate` |
| Executions | `POST /api/notebooks/{id}/executions`, `GET /api/executions/{eid}`, `GET /api/notebooks/{id}/executions`, `POST /api/executions/{eid}/cancel`, `POST /api/notebooks/{id}/paired-experiments`, `GET /api/notebooks/{id}/paired-experiments/{pid}` |
| Experiments | `POST /api/notebooks/{id}/experiment-history`, `GET /api/notebooks/{id}/experiment-history` |
| Verification | `POST /api/notebooks/{id}/verifications`, `GET /api/notebooks/{id}/verifications`, `GET /api/verifications/{vid}` |
| Reports & Artifacts | `POST /api/notebooks/{id}/reports`, `GET /api/notebooks/{id}/reports`, `GET /api/reports/{rid}/{html,pdf,json}`, `GET /api/notebooks/{id}/artifacts` |
| AI Agent | `GET /api/notebooks/{id}/agent/status`, `POST /api/notebooks/{id}/agent/ask`, `POST /api/notebooks/{id}/agent/proactive`, `POST /api/notebooks/{id}/agent/propose-repair`, `POST /api/notebooks/{id}/agent/proposals/{pid}/decide` |

All notebook-scoped routes enforce capability bearer-token authorization (`Authorization: Bearer <access_token>`) validated with constant-time hash comparison.

## Installation, running & testing

See [setup.md](setup.md) for step-by-step setup instructions, or run:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\venv\Scripts\uvicorn.exe backend.app.main:app --reload
python -m http.server 5500 --directory frontend
```

Run tests and synthetic benchmark:

```powershell
.\venv\Scripts\pytest.exe tests -q
.\venv\Scripts\python.exe -m backend.app.services.benchmark_evaluator --output-dir benchmark-results
```

## Security considerations

- Static analysis never runs `exec`, `eval`, or notebook cells during upload or parsing.
- Notebook-referenced file paths and URLs are parsed as AST text only and never accessed by the backend.
- Isolated execution requires Docker with `--network none`, non-root user, read-only rootfs, dropped capabilities, and explicit user-attached datasets.
- AI tokens stay strictly server-side in environment variables; notebook context is secret-redacted and gated behind explicit user opt-in before external transmission.

## Known limitations

- **Static analysis scope**: Variable lineage models recognized top-level assignments in notebook source order; control flow branches, dynamic code execution, shared-object mutation, and runtime row values are outside static reach.
- **Synthetic benchmark scope**: The 12-case fixture suite in `tests/fixtures/leakage_notebooks/` measures rule and offline-fallback behavior on synthetic examples; it is not an estimate of real-world leakage prevalence or live external LLM accuracy.
- **Repair scope**: Automated deterministic repairs cover narrow, unambiguous patterns; complex or design-dependent issues (e.g., entity overlap or target-derived features without clear structure) require human review and manual or carefully approved AI-assisted edits.
- **Verification scope**: Verification checks the specific approved repair and comparability conditions; it is not proof of overall model validity.
