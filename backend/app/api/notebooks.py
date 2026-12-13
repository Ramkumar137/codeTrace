"""Notebook parsing, upload, version analysis, and integrated workflow endpoints."""

from pathlib import Path
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile

from backend.app.api.deps import (
    get_max_upload_size_bytes,
    RESEARCH_OBJECTIVES,
    get_execution_store,
    require_access_token,
)
from backend.app.models.integrated import IntegratedAnalysisResponse
from backend.app.models.notebook import NotebookUploadResponse
from backend.app.services.dataset_analyzer import DatasetAnalysisError
from backend.app.services.integrated_analysis import build_integrated_analysis
from backend.app.services.notebook_parser import NotebookParseError, parse_notebook

router = APIRouter(tags=["notebooks"])


@router.post(
    "/api/notebooks/upload",
    response_model=NotebookUploadResponse,
)
async def upload_notebook(
    file: UploadFile | str | None = File(default=None),
    research_objective: str = Form(default="unspecified"),
):
    """Validate and statically analyze a notebook; retain it for explicit experiments."""
    if file is None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "missing_file",
                "message": "Select a Jupyter Notebook file to upload.",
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
        if research_objective not in RESEARCH_OBJECTIVES:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_research_objective",
                    "message": "Select a supported research objective.",
                },
            )
        filename = file.filename
        if not filename or not filename.strip():
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "missing_filename",
                    "message": "The uploaded file must have a filename.",
                },
            )
        if Path(filename).suffix.lower() != ".ipynb":
            raise HTTPException(
                status_code=415,
                detail={
                    "code": "unsupported_file_type",
                    "message": "Only files with the .ipynb extension are accepted.",
                },
            )

        content = await file.read(get_max_upload_size_bytes() + 1)
        if not content:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "empty_file",
                    "message": "The uploaded notebook file is empty.",
                },
            )
        if len(content) > get_max_upload_size_bytes():
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "file_too_large",
                    "message": (
                        "The uploaded notebook exceeds the configured size limit of "
                        f"{get_max_upload_size_bytes()} bytes."
                    ),
                },
            )

        try:
            notebook = parse_notebook(filename, content, research_objective)
        except NotebookParseError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error

        notebook_id, access_token = get_execution_store().create_original_notebook(
            filename, content, research_objective
        )
        return {
            "status": "success",
            "notebook_id": notebook_id,
            "access_token": access_token,
            "notebook": notebook,
        }
    finally:
        await file.close()


@router.post(
    "/api/analyze-integrated",
    response_model=IntegratedAnalysisResponse,
)
async def analyze_integrated(
    notebook: UploadFile | str | None = File(default=None),
    dataset: UploadFile | str | None = File(default=None),
    research_objective: str = Form(default="unspecified"),
    target_column: str | None = Form(default=None),
    identifier_column: str | None = Form(default=None),
    group_column: str | None = Form(default=None),
    date_column: str | None = Form(default=None),
):
    """Validate and analyze a notebook and CSV as one ML workflow."""
    if notebook is None or dataset is None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "missing_file",
                "message": "Both a Jupyter Notebook and CSV dataset are required.",
            },
        )
    if isinstance(notebook, str) or isinstance(dataset, str):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "missing_filename",
                "message": "Both uploaded files must have filenames.",
            },
        )

    try:
        if research_objective not in RESEARCH_OBJECTIVES:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_research_objective",
                    "message": "Select a supported research objective.",
                },
            )
        notebook_filename = notebook.filename
        dataset_filename = dataset.filename
        if not notebook_filename or Path(notebook_filename).suffix.lower() != ".ipynb":
            raise HTTPException(
                status_code=415,
                detail={
                    "code": "unsupported_notebook_type",
                    "message": "The notebook upload must use the .ipynb extension.",
                },
            )
        if not dataset_filename or Path(dataset_filename).suffix.lower() != ".csv":
            raise HTTPException(
                status_code=415,
                detail={
                    "code": "unsupported_dataset_type",
                    "message": "The dataset upload must use the .csv extension.",
                },
            )

        notebook_content = await notebook.read(get_max_upload_size_bytes() + 1)
        dataset_content = await dataset.read(get_max_upload_size_bytes() + 1)
        if not notebook_content or not dataset_content:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "empty_file",
                    "message": "Neither uploaded file may be empty.",
                },
            )
        if len(notebook_content) > get_max_upload_size_bytes() or len(dataset_content) > get_max_upload_size_bytes():
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "file_too_large",
                    "message": f"Each uploaded file must be at most {get_max_upload_size_bytes()} bytes.",
                },
            )

        try:
            parsed_notebook = parse_notebook(
                notebook_filename, notebook_content, research_objective
            )
            integrated = build_integrated_analysis(
                parsed_notebook,
                dataset_filename,
                dataset_content,
                research_objective=research_objective,
                target_column=target_column,
                identifier_column=identifier_column,
                group_column=group_column,
                date_column=date_column,
            )
        except NotebookParseError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error
        except DatasetAnalysisError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error

        store = get_execution_store()
        notebook_id, access_token = store.create_original_notebook(
            notebook_filename, notebook_content, research_objective
        )
        store.save_integrated_context(notebook_id, integrated)
        return {
            "status": "success",
            "notebook_id": notebook_id,
            "access_token": access_token,
            "notebook": parsed_notebook,
            "integrated_analysis": integrated,
        }
    finally:
        await notebook.close()
        await dataset.close()


@router.post("/api/notebooks/parse")
async def parse_notebook_process(
    file: UploadFile | str | None = File(default=None),
    research_objective: str = Form(default="unspecified"),
):
    """Isolated process API: parse notebook structure, cells, and syntax without session creation."""
    if file is None or isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={"code": "missing_file", "message": "A valid notebook file is required."},
        )
    try:
        content = await file.read(get_max_upload_size_bytes() + 1)
        notebook = parse_notebook(file.filename or "notebook.ipynb", content, research_objective)
        return {"status": "success", "notebook": notebook}
    except NotebookParseError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        ) from error
    finally:
        await file.close()


@router.get(
    "/api/notebooks/{notebook_id}/versions/{version_id}/analysis",
)
async def analyze_notebook_version(
    notebook_id: str,
    version_id: str,
    authorization: str | None = Header(default=None),
):
    """Statically analyze an authorized original or corrected notebook version."""
    token = require_access_token(authorization)
    artifact = get_execution_store().get_notebook_artifact(
        notebook_id, version_id, token
    )
    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "notebook_version_not_found",
                "message": "The notebook version was not found or is not accessible.",
            },
        )
    try:
        notebook = parse_notebook(
            artifact["filename"],
            artifact["content"],
            artifact.get("research_objective"),
        )
    except NotebookParseError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": error.code, "message": error.message},
        ) from error
    return {"notebook": notebook}
