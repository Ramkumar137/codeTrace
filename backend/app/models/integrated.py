"""Response model for joint notebook and dataset analysis."""

from typing import Any, Literal

from pydantic import BaseModel


class IntegratedAnalysisResponse(BaseModel):
    status: Literal["success"]
    notebook_id: str
    access_token: str
    notebook: dict[str, Any]
    integrated_analysis: dict[str, Any]
