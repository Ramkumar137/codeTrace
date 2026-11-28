"""CSV dataset profiling, train/test overlap, and notebook dataset management endpoints."""

from pathlib import Path
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile

from backend.app.api.deps import (
    get_max_upload_size_bytes,
    authorized_notebook,
    get_execution_store,
    read_overlap_upload,
    require_access_token,
)
from backend.app.models.dataset import DatasetAnalysisResponse
from backend.app.services.dataset_analyzer import (
    DatasetAnalysisError,
    analyze_csv_dataset,
)
from backend.app.services.dataset_overlap import analyze_train_test_overlap

router = APIRouter(tags=["datasets"])


@router.post(
    "/api/datasets/analyze",
    response_model=DatasetAnalysisResponse,
)
async def analyze_dataset(file: UploadFile | str | None = File(default=None)):
    """Analyze an explicitly uploaded CSV in memory without saving its contents."""
    if file is None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "missing_file",
                "message": "Select a CSV dataset file to analyze.",
            },
        )
    if isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "missing_filename",
                "message": "The uploaded file must have a filename.",
            },
        )

    try:
        filename = file.filename
        if not filename or not filename.strip():
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "missing_filename",
                    "message": "The uploaded file must have a filename.",
                },
            )
        if Path(filename).suffix.lower() != ".csv":
            raise HTTPException(
                status_code=415,
                detail={
                    "code": "unsupported_file_type",
                    "message": "Only files with the .csv extension are accepted.",
                },
            )

        content = await file.read(get_max_upload_size_bytes() + 1)
        if not content:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "empty_file",
                    "message": "The uploaded CSV file is empty.",
                },
            )
        if len(content) > get_max_upload_size_bytes():
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "file_too_large",
                    "message": (
                        "The uploaded dataset exceeds the configured size limit of "
                        f"{get_max_upload_size_bytes()} bytes."
                    ),
                },
            )

        try:
            dataset = analyze_csv_dataset(filename, content)
        except DatasetAnalysisError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error

        return {"status": "success", "dataset": dataset}
    finally:
        await file.close()


@router.post("/api/datasets/overlap")
async def compare_train_test_datasets(
    train_file: UploadFile | str | None = File(default=None),
    test_file: UploadFile | str | None = File(default=None),
    identifier_column: str | None = Form(default=None),
    group_column: str | None = Form(default=None),
    evaluation_objective: str = Form(default="unspecified"),
):
    """Compare separately uploaded training and test CSVs without saving row values."""
    files = [file for file in (train_file, test_file) if isinstance(file, UploadFile)]
    try:
        train_filename, train_content = await read_overlap_upload(
            train_file, "training"
        )
        test_filename, test_content = await read_overlap_upload(test_file, "test")
        try:
            result = analyze_train_test_overlap(
                train_filename,
                train_content,
                test_filename,
                test_content,
                identifier_column=identifier_column,
                group_column=group_column,
                evaluation_objective=evaluation_objective,
            )
        except DatasetAnalysisError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error
        return {"status": "success", "overlap": result}
    finally:
        for file in files:
            await file.close()


@router.post("/api/notebooks/{notebook_id}/datasets")
async def attach_execution_dataset(
    notebook_id: str,
    file: UploadFile | str | None = File(default=None),
    authorization: str | None = Header(default=None),
):
    """Persist one explicitly selected CSV for later isolated execution."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    if notebook["notebook_type"] != "original":
        raise HTTPException(
            status_code=422,
            detail={
                "code": "dataset_owner_must_be_original",
                "message": "Execution datasets must be associated with the original notebook.",
            },
        )
    if file is None or isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "missing_file",
                "message": "Select a CSV dataset file to attach.",
            },
        )
    try:
        filename = file.filename
        if not filename or not filename.strip():
            raise HTTPException(
                status_code=400,
                detail={"code": "missing_filename", "message": "The dataset needs a filename."},
            )
        if Path(filename).suffix.lower() != ".csv":
            raise HTTPException(
                status_code=415,
                detail={
                    "code": "unsupported_file_type",
                    "message": "Only CSV datasets can be associated with an execution.",
                },
            )
        content = await file.read(get_max_upload_size_bytes() + 1)
        if not content:
            raise HTTPException(
                status_code=400,
                detail={"code": "empty_file", "message": "The uploaded CSV is empty."},
            )
        if len(content) > get_max_upload_size_bytes():
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "file_too_large",
                    "message": (
                        "The uploaded dataset exceeds the configured size limit of "
                        f"{get_max_upload_size_bytes()} bytes."
                    ),
                },
            )
        try:
            analyze_csv_dataset(filename, content)
        except DatasetAnalysisError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error
        dataset_id = get_execution_store().add_dataset(
            notebook["notebook_id"], filename, content
        )
        return {
            "status": "success",
            "dataset": {"dataset_id": dataset_id, "filename": filename},
        }
    finally:
        await file.close()


@router.get("/api/notebooks/{notebook_id}/datasets")
async def list_execution_datasets(
    notebook_id: str,
    authorization: str | None = Header(default=None),
):
    """List datasets explicitly associated with an authorized notebook."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    if notebook["notebook_type"] != "original":
        raise HTTPException(
            status_code=422,
            detail={
                "code": "dataset_owner_must_be_original",
                "message": "Execution datasets are listed from the original notebook.",
            },
        )
    return {
        "datasets": get_execution_store().list_datasets(notebook_id),
    }
