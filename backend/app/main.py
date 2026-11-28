"""
CodeTrace – FastAPI application entry point.

Modular FastAPI application with health checks, pipeline trace, leakage audit,
repairs, executions, experiments, verification, reports, and dataset analysis.
"""

import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import register_api_routers
from backend.app.services.execution_manager import ExecutionManager
from backend.app.services.execution_store import ExecutionStore

DEFAULT_MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_SIZE_BYTES = int(
    os.environ.get("CODETRACE_MAX_UPLOAD_SIZE_BYTES", DEFAULT_MAX_UPLOAD_SIZE_BYTES)
)
if MAX_UPLOAD_SIZE_BYTES <= 0:
    raise RuntimeError("CODETRACE_MAX_UPLOAD_SIZE_BYTES must be greater than zero.")

RESEARCH_OBJECTIVES = {
    "unspecified",
    "generalization",
    "unseen_entities",
    "forecasting",
    "time_series_forecasting",
    "temporal_prediction",
    "future_prediction",
    "future_known_groups",
    "independent_rows",
}

execution_store: ExecutionStore | None = None
execution_manager: ExecutionManager | None = None


def _get_execution_store() -> ExecutionStore:
    global execution_store
    if execution_store is None:
        execution_store = ExecutionStore()
    return execution_store


def _get_execution_manager() -> ExecutionManager:
    global execution_manager
    if execution_manager is None:
        execution_manager = ExecutionManager(_get_execution_store())
    return execution_manager


def _require_access_token(authorization: str | None) -> str:
    from backend.app.api.deps import require_access_token
    return require_access_token(authorization)


def _authorized_notebook(notebook_id: str, token: str) -> dict:
    from backend.app.api.deps import authorized_notebook
    return authorized_notebook(notebook_id, token)


def _paired_status(original_execution: dict, corrected_execution: dict) -> str:
    from backend.app.api.deps import paired_status
    return paired_status(original_execution, corrected_execution)


class HealthCheckAccessLogFilter(logging.Filter):
    """Hide successful health-check requests from Uvicorn's access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        arguments = record.args
        if not isinstance(arguments, tuple) or len(arguments) < 5:
            return True
        _, method, path, _, status_code = arguments[:5]
        return not (
            method == "GET"
            and isinstance(path, str)
            and path.split("?", maxsplit=1)[0] == "/api/health"
            and status_code == 200
        )


logging.getLogger("uvicorn.access").addFilter(HealthCheckAccessLogFilter())

app = FastAPI(
    title="CodeTrace API",
    description=(
        "Validates and analyzes notebooks, and supports explicitly requested "
        "Docker-isolated notebook experiments with evidence-based repair verification."
    ),
    version="0.1.0",
)

# Origins allowed to call this API during local development.
# Add or remove entries here when the deployment origin changes.
ALLOWED_ORIGINS = [
    "http://127.0.0.1:5500",   # VS Code Live Server default
    "http://localhost:5500",
    "http://127.0.0.1:8080",   # common alternative dev-server port
    "http://localhost:8080",
    "https://codetrace-1.web.app",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-CodeTrace-Notebook-ID"],
)

# Register modular domain and backend process API routers
register_api_routers(app)

__all__ = [
    "ALLOWED_ORIGINS",
    "DEFAULT_MAX_UPLOAD_SIZE_BYTES",
    "HealthCheckAccessLogFilter",
    "MAX_UPLOAD_SIZE_BYTES",
    "RESEARCH_OBJECTIVES",
    "_authorized_notebook",
    "_get_execution_manager",
    "_get_execution_store",
    "_paired_status",
    "_require_access_token",
    "app",
    "execution_manager",
    "execution_store",
]
