"""Standalone Pipeline Trace Process API."""

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.api.deps import get_max_upload_size_bytes
from backend.app.services.notebook_parser import NotebookParseError, parse_notebook
from backend.app.services.pipeline_trace import build_pipeline_trace

router = APIRouter(tags=["pipeline"])


@router.post("/api/pipeline/trace")
async def extract_pipeline_trace(file: UploadFile | str | None = File(default=None)):
    """Isolated process API: parse notebook and reconstruct the ML dependency graph."""
    if file is None or isinstance(file, str):
        raise HTTPException(
            status_code=400,
            detail={"code": "missing_file", "message": "A notebook (.ipynb) file is required."},
        )
    try:
        content = await file.read(get_max_upload_size_bytes() + 1)
        notebook = parse_notebook(file.filename or "workflow.ipynb", content)
        analysis = notebook.get("analysis", {})
        trace = analysis.get("pipeline_trace") or build_pipeline_trace(analysis, notebook.get("cells", []))
        return {
            "status": "success",
            "pipeline_trace": trace,
            "pipeline_graph": analysis.get("pipeline_graph", {}),
            "operations": analysis.get("operations", {}),
        }
    except NotebookParseError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        ) from error
    finally:
        await file.close()
