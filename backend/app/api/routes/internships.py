"""Mounts the internship routes (defined in jobs.py) at /api/v1/internships via app.api.router."""
from app.api.routes.jobs import internships_v1_router as v1_router

__all__ = ["v1_router"]
