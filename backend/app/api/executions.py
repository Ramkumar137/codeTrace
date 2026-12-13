"""Executions and Paired Experiments API router."""

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Header, HTTPException, Response

from backend.app.api.deps import (
    authorized_notebook,
    get_execution_manager,
    get_execution_store,
    paired_status,
    require_access_token,
)
from backend.app.models.execution import (
    ExecutionRequest,
    ExecutionStatusResponse,
    PairedExecutionRequest,
)
from backend.app.services.execution_manager import ExecutionRequestError
from backend.app.services.notebook_parser import NotebookParseError, parse_notebook
from backend.app.services.verification_engine import build_verification

router = APIRouter(tags=["executions"])


@router.get("/api/executions/environment")
async def get_execution_environment():
    """Report isolated runner availability and sandbox resource limits."""
    runner = get_execution_manager().runner
    available = await runner.is_available()
    environment = getattr(runner, "environment", {})
    image = getattr(runner, "image", None) or environment.get(
        "image", "codetrace-notebook-runner:1.0.0"
    )
    return {
        "available": available,
        "image": image,
        "environment": environment,
        "message": (
            f"Isolated runner ready ({image})."
            if available
            else f"Isolated execution unavailable: start Docker and build {image}."
        ),
    }


@router.post(
    "/api/notebooks/{notebook_id}/executions",
    response_model=ExecutionStatusResponse,
    status_code=202,
)
async def start_notebook_execution(
    notebook_id: str,
    request: ExecutionRequest,
    authorization: str | None = Header(default=None),
):
    """Explicitly enqueue this original or approved corrected notebook."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    if notebook["notebook_type"] == "corrected" and not notebook["approved"]:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "corrected_notebook_not_approved",
                "message": "Only an approved corrected notebook can be executed.",
            },
        )
    try:
        execution = await get_execution_manager().start(
            notebook, request.dataset_ids, token
        )
    except ExecutionRequestError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_execution_request", "message": str(error)},
        ) from error
    if execution["status"] == "unavailable":
        raise HTTPException(
            status_code=503,
            detail={
                "code": "execution_unavailable",
                "message": execution["error_details"]["message"],
                "execution": execution,
            },
        )
    return execution


@router.get(
    "/api/executions/{execution_id}",
    response_model=ExecutionStatusResponse,
)
async def get_notebook_execution(
    execution_id: str,
    authorization: str | None = Header(default=None),
):
    """Get persisted status, captured cell results, and environment metadata."""
    token = require_access_token(authorization)
    execution = get_execution_store().get_execution(execution_id, token)
    if execution is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "execution_not_found",
                "message": "The execution was not found or is not accessible.",
            },
        )
    return execution


@router.get(
    "/api/notebooks/{notebook_id}/executions",
)
async def list_notebook_executions(
    notebook_id: str,
    authorization: str | None = Header(default=None),
):
    """List saved original/corrected runs without starting new experiments."""
    token = require_access_token(authorization)
    executions = get_execution_store().list_executions(notebook_id, token)
    if executions is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "notebook_not_found",
                "message": "The notebook was not found or is not accessible.",
            },
        )
    return {"executions": executions}


@router.post(
    "/api/notebooks/{notebook_id}/paired-experiments",
    status_code=202,
)
async def start_paired_experiment(
    notebook_id: str,
    request: PairedExecutionRequest,
    authorization: str | None = Header(default=None),
):
    """Explicitly run an original and an approved correction on the same datasets."""
    token = require_access_token(authorization)
    store = get_execution_store()
    original = authorized_notebook(notebook_id, token)
    corrected = store.get_notebook(request.corrected_notebook_id, token)
    if original["notebook_type"] != "original":
        raise HTTPException(
            status_code=422,
            detail={
                "code": "original_notebook_required",
                "message": "Paired experiments must be started from the original notebook.",
            },
        )
    if (
        corrected is None
        or corrected["notebook_type"] != "corrected"
        or corrected["original_notebook_id"] != notebook_id
        or not corrected["approved"]
        or not store.get_approved_repairs(corrected["notebook_id"], token)
    ):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "approved_repair_required",
                "message": "Select an approved corrected notebook with persisted repair evidence.",
            },
        )
    try:
        original_execution, corrected_execution = (
            await get_execution_manager().start_pair(
                original, corrected, request.dataset_ids, token
            )
        )
    except ExecutionRequestError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_paired_execution", "message": str(error)},
        ) from error

    pair = store.create_paired_experiment(
        notebook_id,
        corrected["notebook_id"],
        original_execution["execution_id"],
        corrected_execution["execution_id"],
    )
    return {
        "pair": pair,
        "status": paired_status(original_execution, corrected_execution),
        "notebooks": {
            "original": {"filename": original["filename"], "type": "original"},
            "corrected": {
                "filename": corrected["filename"],
                "type": "corrected",
            },
        },
        "original_execution": original_execution,
        "corrected_execution": corrected_execution,
    }


@router.get(
    "/api/notebooks/{notebook_id}/paired-experiments",
)
async def list_paired_experiments(
    notebook_id: str,
    authorization: str | None = Header(default=None),
):
    token = require_access_token(authorization)
    pairs = get_execution_store().list_paired_experiments(notebook_id, token)
    if pairs is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "notebook_not_found",
                "message": "The original notebook was not found or is not accessible.",
            },
        )
    return {"paired_experiments": pairs}


@router.get(
    "/api/notebooks/{notebook_id}/paired-experiments/{pair_id}",
)
async def get_paired_experiment(
    notebook_id: str,
    pair_id: str,
    authorization: str | None = Header(default=None),
):
    """Return both stored runs and finalize evidence verification when terminal."""
    token = require_access_token(authorization)
    store = get_execution_store()
    pair = store.get_paired_experiment(pair_id, token)
    if pair is None or pair["original_notebook_id"] != notebook_id:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "paired_experiment_not_found",
                "message": "The paired experiment was not found or is not accessible.",
            },
        )
    original_execution = store.get_execution(pair["original_execution_id"], token)
    corrected_execution = store.get_execution(pair["corrected_execution_id"], token)
    if original_execution is None or corrected_execution is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "execution_not_found",
                "message": "One or both paired execution records are unavailable.",
            },
        )
    original_notebook = store.get_notebook(notebook_id, token)
    corrected_notebook = store.get_notebook(pair["corrected_notebook_id"], token)
    verification = pair["verification_result"]
    if (
        verification is None
        and original_execution["status"] not in {"queued", "running"}
        and corrected_execution["status"] not in {"queued", "running"}
    ):
        original_record = store.get_notebook_for_repair(notebook_id, token)
        corrected_record = store.get_notebook(pair["corrected_notebook_id"], token)
        approved_repairs = store.get_approved_repairs(
            pair["corrected_notebook_id"], token
        )
        if original_record is None or corrected_record is None or not approved_repairs:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "paired_verification_evidence_unavailable",
                    "message": "Stored notebook or approved repair evidence is unavailable.",
                },
            )
        try:
            original_analysis = parse_notebook(
                original_record["filename"],
                bytes(original_record["content"]),
                original_record.get("research_objective"),
            )
            corrected_analysis = parse_notebook(
                corrected_record["filename"],
                bytes(corrected_record["content"]),
                corrected_record.get("research_objective"),
            )
            verification = build_verification(
                original_notebook={**original_analysis, "notebook_id": notebook_id},
                corrected_notebook={
                    **corrected_analysis,
                    "notebook_id": pair["corrected_notebook_id"],
                },
                approved_repairs=approved_repairs,
                original_execution=original_execution,
                corrected_execution=corrected_execution,
            )
        except (NotebookParseError, ValueError) as error:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "paired_verification_failed",
                    "message": str(error),
                },
            ) from error
        verification = store.save_paired_verification(pair_id, verification)

    return {
        "pair": pair,
        "status": paired_status(original_execution, corrected_execution),
        "notebooks": {
            "original": {
                "filename": original_notebook["filename"],
                "type": "original",
            },
            "corrected": {
                "filename": corrected_notebook["filename"],
                "type": "corrected",
            },
        },
        "original_execution": original_execution,
        "corrected_execution": corrected_execution,
        "verification": verification,
        "comparison": verification["comparison"] if verification else None,
    }


@router.get(
    "/api/executions/{execution_id}/notebook",
)
async def download_executed_notebook(
    execution_id: str,
    authorization: str | None = Header(default=None),
):
    """Download a generated notebook artifact only after an authorized run."""
    token = require_access_token(authorization)
    execution = get_execution_store().get_execution(execution_id, token)
    if execution is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "execution_not_found",
                "message": "The execution was not found or is not accessible.",
            },
        )
    artifact = get_execution_store().get_artifact(execution_id, token)
    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "execution_artifact_unavailable",
                "message": "No executed notebook artifact is available for this run.",
            },
        )
    filename = Path(execution["notebook_filename"]).stem + "-executed.ipynb"
    return Response(
        content=artifact,
        media_type="application/x-ipynb+json",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )


@router.post(
    "/api/executions/{execution_id}/cancel",
    response_model=ExecutionStatusResponse,
)
async def cancel_notebook_execution(
    execution_id: str,
    authorization: str | None = Header(default=None),
):
    """Cancel an active run by stopping its isolated Docker container."""
    token = require_access_token(authorization)
    execution = get_execution_store().get_execution(execution_id, token)
    if execution is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "execution_not_found",
                "message": "The execution was not found or is not accessible.",
            },
        )
    cancelled = await get_execution_manager().cancel(execution_id)
    if not cancelled:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "execution_not_active",
                "message": "Only an active execution can be cancelled.",
            },
        )
    result = get_execution_store().get_execution(execution_id, token)
    if result is None:
        raise RuntimeError("The cancelled execution could not be loaded.")
    return result
