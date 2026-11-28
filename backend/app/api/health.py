"""Health and root endpoints."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/")
def read_root():
    """Root endpoint - confirms the API is running."""
    return {"status": "ok", "message": "CodeTrace API is running."}


@router.get("/api/health")
def api_health():
    """Health-check endpoint consumed by the frontend status panel."""
    return {"status": "healthy", "service": "CodeTrace API"}
