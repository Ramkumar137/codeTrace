"""Shared API dependencies, helpers, and runtime stores."""

import os
from pathlib import Path
from fastapi import HTTPException, UploadFile

from backend.app.agents.ai_agent import CodeTraceAgent
from backend.app.services.execution_manager import ExecutionManager
from backend.app.services.execution_store import ExecutionStore

DEFAULT_MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_SIZE_BYTES = int(
    os.environ.get("CODETRACE_MAX_UPLOAD_SIZE_BYTES", DEFAULT_MAX_UPLOAD_SIZE_BYTES)
)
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
if MAX_UPLOAD_SIZE_BYTES <= 0:
    raise RuntimeError("CODETRACE_MAX_UPLOAD_SIZE_BYTES must be greater than zero.")


def get_execution_store() -> ExecutionStore:
    import backend.app.main as main
    return main._get_execution_store()


def get_execution_manager() -> ExecutionManager:
    import backend.app.main as main
    return main._get_execution_manager()


def get_ai_agent() -> CodeTraceAgent:
    return CodeTraceAgent(get_execution_store())


def get_max_upload_size_bytes() -> int:
    import backend.app.main as main
    return getattr(main, "MAX_UPLOAD_SIZE_BYTES", MAX_UPLOAD_SIZE_BYTES)


def require_access_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "unauthorized",
                "message": "A valid notebook access token is required.",
            },
        )
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "unauthorized",
                "message": "A valid notebook access token is required.",
            },
        )
    return token


def authorized_notebook(notebook_id: str, token: str) -> dict:
    notebook = get_execution_store().get_notebook(notebook_id, token)
    if notebook is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "unauthorized",
                "message": "A valid notebook access token is required.",
            },
        )
    return notebook


def paired_status(original_execution: dict, corrected_execution: dict) -> str:
    statuses = {original_execution["status"], corrected_execution["status"]}
    if "running" in statuses:
        return "running"
    if "queued" in statuses:
        return "queued"
    if statuses == {"completed"}:
        return "completed"
    for status in ("unavailable", "timed_out", "cancelled", "failed"):
        if status in statuses:
            return status
    return "failed"


async def read_overlap_upload(
    file: UploadFile | str | None, label: str
) -> tuple[str, bytes]:
    if file is None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": f"missing_{label}_file",
                "message": f"Select a {label} CSV file.",
            },
        )
    if isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={
                "code": f"missing_{label}_filename",
                "message": f"The {label} upload must have a filename.",
            },
        )
    if not file.filename or Path(file.filename).suffix.lower() != ".csv":
        raise HTTPException(
            status_code=415,
            detail={
                "code": "unsupported_file_type",
                "message": f"The {label} upload must be a .csv file.",
            },
        )
    max_size = get_max_upload_size_bytes()
    content = await file.read(max_size + 1)
    if not content:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "empty_file",
                "message": f"The {label} CSV file is empty.",
            },
        )
    if len(content) > max_size:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "file_too_large",
                "message": (
                    f"The {label} CSV exceeds the configured size limit of "
                    f"{max_size} bytes."
                ),
            },
        )
    return file.filename, content
