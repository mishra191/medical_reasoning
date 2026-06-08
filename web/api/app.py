"""FastAPI application factory."""

from dotenv import load_dotenv
load_dotenv()  # Must run before any module reads ANTHROPIC_API_KEY

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from web.api.routes_analyze import router as analyze_router
from web.api.routes_health import router as health_router
from web.api.routes_pathways import router as pathways_router
from web.api.routes_reports import router as reports_router
from web.api.routes_guideline_review import router as guideline_review_router
from web.api.routes_review import router as review_router
from web.api.routes_scenarios import router as scenarios_router


def create_app() -> FastAPI:
    application = FastAPI(
        title="Clinical Pathway Deviation Detection API",
        description="Formal reasoning engine for detecting deviations from evidence-based clinical guidelines.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router, prefix="/api/v1")
    application.include_router(pathways_router, prefix="/api/v1")
    application.include_router(analyze_router, prefix="/api/v1")
    application.include_router(reports_router, prefix="/api/v1")
    application.include_router(scenarios_router, prefix="/api/v1")
    application.include_router(review_router, prefix="/api/v1")
    application.include_router(guideline_review_router, prefix="/api/v1")

    return application


app = create_app()
