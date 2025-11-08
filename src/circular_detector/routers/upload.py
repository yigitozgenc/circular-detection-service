"""
Image upload endpoints
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, status
from pathlib import Path
import logging

from src.circular_detector.config.settings import settings
from src.circular_detector.models.schemas import ImageUploadResponse, ErrorResponse
from src.circular_detector.storage import storage_manager
from src.circular_detector.clients.database import db_client

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post(
    "/images/upload",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse, "description": "Bad request"},
        413: {"model": ErrorResponse, "description": "File too large"}
    }
)
async def upload_image(
    file: UploadFile = File(..., description="Image file to upload")
):
    """
    Upload an image for circular object detection
    """
    
    # Validate file extension
    file_extension = Path(file.filename).suffix.lower().strip('.')
    if file_extension not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed: {settings.allowed_extensions}"
        )
    
    # Validate file size
    file.file.seek(0, 2)  # Seek to end
    file_size = file.file.tell()
    file.file.seek(0)  # Reset to beginning
    
    if file_size > settings.max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Max size: {settings.max_upload_size} bytes"
        )
    
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty file"
        )
    
    try:
        # Save file to storage (S3 or local)
        image_id, public_url, metadata = storage_manager.save_image(
            file.file,
            file.filename
        )
        
        # Ensure public_url is not None or empty
        if not public_url:
            raise ValueError("Failed to get public URL for uploaded image")
        
        # Create database record
        db_client.create_image_record(
            image_id=image_id,
            filename=file.filename,
            file_path=public_url,  # Store public URL (MinIO URL or local path)
            file_size=file_size,
            width=metadata.get("width", 0),
            height=metadata.get("height", 0),
            format=metadata.get("format", "unknown")
        )
        
        logger.info(f"Image uploaded successfully: {image_id}, URL: {public_url}")
        
        return ImageUploadResponse(
            image_id=image_id,
            filename=file.filename,
            file_size=file_size,
            url=public_url
        )
        
    except Exception as e:
        logger.error(f"Error uploading image: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error uploading image: {str(e)}"
        )


@router.get("/images/{image_id}/info")
async def get_image_info(image_id: str):
    """Get image information by ID"""
    
    record = db_client.get_image_record(image_id)
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image not found: {image_id}"
        )
    
    return {
        "image_id": record.id,
        "filename": record.filename,
        "file_size": record.file_size,
        "dimensions": {
            "width": record.width,
            "height": record.height
        },
        "format": record.format,
        "status": record.status,
        "object_count": record.object_count,
        "uploaded_at": record.uploaded_at,
        "processed_at": record.processed_at
    }