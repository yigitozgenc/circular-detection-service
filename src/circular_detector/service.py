"""
Circular Object Detection Service - Main Entrypoint
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from starlette_exporter import PrometheusMiddleware, handle_metrics

from src.circular_detector.config.settings import settings
from src.circular_detector.config.logging import setup_logging
from src.circular_detector.routers import upload, health, detection
from src.circular_detector.clients.triton_client import triton_client

import logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    # Startup
    logger.info("Starting Circular Object Detection Service...")
    logger.info(f"Environment: {settings.environment}")
    logger.info(f"Storage path: {settings.storage_path}")
    
    # Check Triton (REQUIRED - no fallback)
    logger.info("Checking Triton Inference Server (REQUIRED)...")
    
    if triton_client.is_available:
        protocol = "gRPC" if triton_client.use_grpc else "HTTP"
        logger.info(f"✓ Triton Inference Server: AVAILABLE ({protocol})")
        logger.info(f"  - HTTP URL: {triton_client.http_url}")
        logger.info(f"  - gRPC URL: {triton_client.grpc_url}")
        logger.info(f"  - Model: {triton_client.model_name}")
        logger.info("  → System ready for inference")
    else:
        logger.error("✗ Triton Inference Server: NOT AVAILABLE")
        logger.error("  → ERROR: Triton is REQUIRED for inference")
        logger.error("  → Start Triton with: make triton-start")
        logger.error("  → Or: docker-compose up triton")
        logger.error("  → Service will start but detection requests will fail!")
        # Don't raise - let service start but detection will fail with 503
    
    yield
    
    # Shutdown
    logger.info("Shutting down service...")


def create_application() -> FastAPI:
    """Create and configure FastAPI application"""
    
    # Setup logging
    setup_logging()
    
    app = FastAPI(
        title="Circular Object Detection API",
        description="API for detecting and managing circular objects in images using Triton Inference Server",
        version="0.2.0",
        lifespan=lifespan,
        docs_url="/swagger",  # Swagger UI endpoint
        redoc_url="/redoc"  # ReDoc endpoint
    )
    
    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Prometheus metrics middleware
    app.add_middleware(
        PrometheusMiddleware,
        skip_paths=[
            "/swagger",
            "/redoc",
            "/openapi.json",
            "/metrics",
            "/health",
            "/api/v1/health",
        ],
        app_name="circular_detector",
        prefix="circular_detector",
    )
    
    # Add /metrics endpoint for Prometheus scraping
    app.add_route("/metrics", handle_metrics)
    
    # Include routers
    app.include_router(health.router, tags=["health"])
    app.include_router(upload.router, prefix="/api/v1", tags=["images"])
    app.include_router(detection.router, prefix="/api/v1", tags=["detection"])
    
    return app


app = create_application()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.circular_detector.service:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )