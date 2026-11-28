"""Experiment History and Tracking API router."""

import json
import math

from fastapi import APIRouter, Header, HTTPException

from backend.app.api.deps import (
    authorized_notebook,
    get_execution_store,
    require_access_token,
)
from backend.app.models.experiment import ExperimentHistoryRequest
from backend.app.services.experiment_tracker import (
    analyze_experiment_history,
    fingerprint_dataset_version,
    fingerprint_datasets,
    make_experiment_record,
)

router = APIRouter(tags=["experiments"])


@router.post(
    "/api/notebooks/{notebook_id}/experiment-history",
)
async def record_experiment_history(
    notebook_id: str,
    request: ExperimentHistoryRequest,
    authorization: str | None = Header(default=None),
):
    """Persist one explicitly supplied experiment record for this notebook."""
    token = require_access_token(authorization)
    store = get_execution_store()
    notebook = authorized_notebook(notebook_id, token)
    if notebook["notebook_type"] != "original":
        raise HTTPException(
            status_code=422,
            detail={
                "code": "original_notebook_required",
                "message": "Experiment history is recorded against the original notebook.",
            },
        )
    if not math.isfinite(request.metric_value):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_metric_value",
                "message": "The metric value must be finite.",
            },
        )
    try:
        serialized_parameters = json.dumps(
            request.hyperparameters, allow_nan=False, ensure_ascii=False
        )
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_hyperparameters",
                "message": "Hyperparameters must be JSON-compatible finite values.",
            },
        ) from error
    if len(serialized_parameters.encode("utf-8")) > 16_384:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "hyperparameters_too_large",
                "message": "Hyperparameters must not exceed 16 KiB.",
            },
        )

    if request.dataset_ids:
        datasets = store.get_datasets(notebook_id, request.dataset_ids)
        if datasets is None:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_dataset_ids",
                    "message": "Every selected dataset must be associated with this notebook.",
                },
            )
        dataset_fingerprint = fingerprint_datasets(datasets)
    elif request.dataset_version and request.dataset_version.strip():
        dataset_fingerprint = fingerprint_dataset_version(request.dataset_version)
    else:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "dataset_version_required",
                "message": "Supply associated dataset IDs or a dataset version label.",
            },
        )

    previous_records = store.list_experiment_history(notebook_id, token)
    if previous_records is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "notebook_not_found",
                "message": "The notebook was not found or is not accessible.",
            },
        )
    record = make_experiment_record(
        request.model_dump(),
        dataset_fingerprint,
        previous_records[-1]["experiment_id"] if previous_records else None,
    )
    stored = store.create_experiment_history(notebook_id, token, record)
    if stored is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "notebook_not_found",
                "message": "The notebook was not found or is not accessible.",
            },
        )
    records = [*previous_records, stored]
    return {
        "status": "success",
        "experiment": stored,
        "experiments": records,
        "analysis": analyze_experiment_history(records),
    }


@router.get(
    "/api/notebooks/{notebook_id}/experiment-history",
)
async def get_experiment_history(
    notebook_id: str,
    authorization: str | None = Header(default=None),
):
    token = require_access_token(authorization)
    records = get_execution_store().list_experiment_history(notebook_id, token)
    if records is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "notebook_not_found",
                "message": "The notebook was not found or is not accessible.",
            },
        )
    return {
        "experiments": records,
        "analysis": analyze_experiment_history(records),
    }
