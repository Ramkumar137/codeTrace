"""Standalone Leakage and Evaluation Audit Process API."""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from backend.app.api.deps import get_max_upload_size_bytes, RESEARCH_OBJECTIVES
from backend.app.services.notebook_parser import NotebookParseError, parse_notebook

router = APIRouter(tags=["audit"])


@router.post("/api/audit/detect")
async def detect_leakage_and_risks(
    file: UploadFile | str | None = File(default=None),
    research_objective: str = Form(default="unspecified"),
):
    """Isolated process API: audit notebook for data leakage, temporal risks, and evaluation flaws."""
    if file is None or isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={"code": "missing_file", "message": "A notebook (.ipynb) file is required."},
        )
    if research_objective not in RESEARCH_OBJECTIVES:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_research_objective", "message": "Select a supported research objective."},
        )
    try:
        content = await file.read(get_max_upload_size_bytes() + 1)
        notebook = parse_notebook(file.filename or "workflow.ipynb", content, research_objective)
        analysis = notebook.get("analysis", {})
        findings = analysis.get("findings", [])
        return {
            "status": "success",
            "findings_count": len(findings),
            "findings": findings,
            "analysis_summary": analysis.get("analysis_summary", ""),
            "confidence_definitions": analysis.get("confidence_definitions", {}),
            "severity_definitions": analysis.get("severity_definitions", {}),
            "limitations": analysis.get("limitations", []),
        }
    except NotebookParseError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        ) from error
    finally:
        await file.close()
