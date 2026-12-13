"""API package routers and registration."""

from fastapi import FastAPI

from backend.app.api.agent import router as agent_router
from backend.app.api.audit import router as audit_router
from backend.app.api.datasets import router as datasets_router
from backend.app.api.executions import router as executions_router
from backend.app.api.experiments import router as experiments_router
from backend.app.api.health import router as health_router
from backend.app.api.notebooks import router as notebooks_router
from backend.app.api.pipeline import router as pipeline_router
from backend.app.api.repairs import router as repairs_router
from backend.app.api.reports import router as reports_router
from backend.app.api.verifications import router as verifications_router

all_routers = [
    health_router,
    notebooks_router,
    pipeline_router,
    audit_router,
    repairs_router,
    executions_router,
    experiments_router,
    verifications_router,
    reports_router,
    datasets_router,
    agent_router,
]


def register_api_routers(app: FastAPI) -> None:
    """Register all modular domain and process routers onto the FastAPI application."""
    for router in all_routers:
        app.include_router(router)


__all__ = [
    "agent_router",
    "all_routers",
    "audit_router",
    "datasets_router",
    "executions_router",
    "experiments_router",
    "health_router",
    "notebooks_router",
    "pipeline_router",
    "register_api_routers",
    "repairs_router",
    "reports_router",
    "verifications_router",
]
