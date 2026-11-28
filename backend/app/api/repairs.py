"""Repair Center API router."""

import hashlib
import hmac
import json
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Header, HTTPException, Response, UploadFile

from backend.app.api.deps import (
    get_max_upload_size_bytes,
    RESEARCH_OBJECTIVES,
    get_execution_store,
    require_access_token,
)
from backend.app.services.notebook_parser import NotebookParseError, parse_notebook
from backend.app.services.repair_engine import RepairError, generate_corrected_notebook

router = APIRouter(tags=["repairs"])


@router.post("/api/notebooks/repairs/generate")
@router.post("/api/repairs/generate")
async def generate_notebook_repairs(
    file: UploadFile | str | None = File(default=None),
    repair_ids: str = Form(default="[]"),
    notebook_id: str | None = Form(default=None),
    research_objective: str = Form(default="unspecified"),
    authorization: str | None = Header(default=None),
):
    """Generate a separate notebook from explicitly approved deterministic repairs."""
    if file is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "missing_file", "message": "Select the original notebook file."},
        )
    if isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={"code": "missing_filename", "message": "The notebook file needs a filename."},
        )

    try:
        filename = file.filename
        if not filename or not filename.strip():
            raise HTTPException(
                status_code=400,
                detail={"code": "missing_filename", "message": "The notebook file needs a filename."},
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
                detail={"code": "empty_file", "message": "The uploaded notebook is empty."},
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

        original_record = None
        if notebook_id:
            token = require_access_token(authorization)
            original_record = get_execution_store().get_notebook_for_repair(
                notebook_id, token
            )
            if original_record is None:
                raise HTTPException(
                    status_code=401,
                    detail={
                        "code": "unauthorized",
                        "message": "A valid original notebook access token is required.",
                    },
                )
            if not hmac.compare_digest(
                hashlib.sha256(content).digest(),
                hashlib.sha256(bytes(original_record["content"])).digest(),
            ):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "notebook_mismatch",
                        "message": (
                            "The repair input does not match the stored original notebook."
                        ),
                    },
                )

        try:
            selected_ids = json.loads(repair_ids)
        except json.JSONDecodeError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_repair_ids", "message": "Repair selections must be valid JSON."},
            ) from error
        if (
            not isinstance(selected_ids, list)
            or not selected_ids
            or any(not isinstance(item, str) for item in selected_ids)
            or len(selected_ids) != len(set(selected_ids))
        ):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_repair_ids",
                    "message": "Approve one or more distinct repair IDs.",
                },
            )

        if original_record is not None:
            research_objective = original_record.get(
                "research_objective", "unspecified"
            )
        elif research_objective not in RESEARCH_OBJECTIVES:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_research_objective",
                    "message": "Select a supported research objective.",
                },
            )

        try:
            parsed_notebook = parse_notebook(
                filename, content, research_objective
            )
            corrected_content, corrected_filename = generate_corrected_notebook(
                content, filename, selected_ids, research_objective
            )
        except NotebookParseError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error
        except RepairError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.message},
            ) from error

        response_headers = {
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(corrected_filename)}"
            )
        }
        if original_record is not None:
            repairs_by_id = {
                repair["repair_id"]: repair
                for repair in parsed_notebook["analysis"]["repairs"]
            }
            findings_by_id = {
                finding["id"]: finding
                for finding in parsed_notebook["analysis"]["findings"]
            }
            approved_repairs = [
                {
                    "repair": repairs_by_id[repair_id],
                    "finding": findings_by_id[repairs_by_id[repair_id]["finding_id"]],
                }
                for repair_id in selected_ids
            ]
            corrected_id = get_execution_store().create_corrected_notebook(
                original_record,
                corrected_filename,
                corrected_content,
                approved_repairs,
            )
            response_headers["X-CodeTrace-Notebook-ID"] = corrected_id

        return Response(
            content=corrected_content,
            media_type="application/x-ipynb+json",
            headers=response_headers,
        )
    finally:
        await file.close()
