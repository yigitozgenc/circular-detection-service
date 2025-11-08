"""
Health check endpoints
"""
from fastapi import APIRouter

from src.circular_detector.config.settings import settings
from src.circular_detector.models.schemas import HealthResponse
from src.circular_detector.clients.triton_client import triton_client

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        service=settings.service_name,
        version=settings.api_version
    )


@router.get("/ready")
async def readiness_check():
    """Readiness check endpoint with dependency status"""
    # Check Triton availability dynamically (may have started after service startup)
    triton_available = triton_client.check_and_refresh()
    
    checks = {
        "storage": True,
        "database": True,
        "inference_backend": {
            "triton": {
                "available": triton_available,
                "protocol": "gRPC" if (triton_available and triton_client.use_grpc) else "HTTP" if triton_available else None,
                "url": triton_client.grpc_url if (triton_available and triton_client.use_grpc) else triton_client.http_url if triton_available else None
            }
        }
    }
    
    if not triton_available:
        checks["warning"] = "Triton Inference Server is REQUIRED but not available!"
        checks["instruction"] = "Start Triton with: make triton-start or docker-compose up triton"
    
    return {
        "status": "ready" if triton_available else "degraded",
        "checks": checks
    }