"""
Detection endpoints for circular object detection
"""
from fastapi import APIRouter, HTTPException, status, BackgroundTasks, Request, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse
from typing import List
from pathlib import Path
import logging
import uuid
import time

from src.circular_detector.config.settings import settings
from src.circular_detector.models.schemas import (
    CircularObjectListResponse,
    CircularObjectDetailResponse,
    CircularObject,
    BoundingBox,
    ImageStatus
)
from src.circular_detector.clients.database import db_client
from src.circular_detector.storage import storage_manager
from src.circular_detector.clients.triton_client import triton_client
from src.circular_detector.utilities.visualization import create_visualization, create_mask, create_overlay_image

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/images/{image_id}/detect")
async def detect_objects(
    image_id: str,
    request: Request,
    background_tasks: BackgroundTasks
):
    """
    Run circular object detection on uploaded image
    """
    # Check if image exists
    image_record = db_client.get_image_record(image_id)
    if not image_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image not found: {image_id}"
        )
    
    # Check if already processed
    if image_record.status == ImageStatus.COMPLETED:
        return {
            "message": "Image already processed",
            "image_id": image_id,
            "status": "completed",
            "object_count": image_record.object_count
        }
    
    # Triton is REQUIRED - no fallback to YOLO
    # Check availability dynamically (Triton may have been started after service startup)
    if not triton_client.check_and_refresh():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Triton Inference Server is not available. Start Triton with: make triton-start or docker-compose up triton"
        )
    
    # Protocol override via header
    protocol_header = request.headers.get("X-Triton-Protocol", "").lower()
    use_grpc = None  # None = use default from settings
    
    if protocol_header in ["grpc", "http"]:
        use_grpc = protocol_header == "grpc"
        logger.info(f"Protocol override: {protocol_header.upper()}")
    
    # Update status to processing
    db_client.update_image_status(image_id, ImageStatus.PROCESSING)
    
    # Run detection with Triton (REQUIRED)
    try:
        logger.info(f"Starting detection for image: {image_id} using Triton")
        
        # Get image path for processing
        # Extract extension from file_path (could be URL or local path)
        file_path_str = image_record.file_path
        if '?' in file_path_str:
            # Remove query parameters from URL
            file_path_str = file_path_str.split('?')[0]
        
        # Extract extension from filename
        if '.' in file_path_str:
            # Try to get extension from the last part of the path
            file_extension = '.' + file_path_str.split('.')[-1].lower()
            # Validate extension is reasonable (not too long, matches image extensions)
            if len(file_extension) > 6 or file_extension not in ['.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp']:
                file_extension = '.jpg'  # Default fallback
        else:
            file_extension = '.jpg'  # Default fallback
        
        image_path = storage_manager.get_temp_path_for_processing(image_id, file_extension)
        logger.info(f"Image path for processing: {image_path}")
        
        if not image_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Image file not found: {image_path}"
            )
        
        # Override protocol if specified
        if use_grpc is not None:
            triton_client.protocol = "grpc" if use_grpc else "http"
            triton_client.use_grpc = use_grpc
            if use_grpc:
                triton_client.client = triton_client.grpc_client
            else:
                triton_client.client = triton_client.http_client
        
        # Run detection with timing
        inference_start = time.time()
        detections = triton_client.detect(image_path)
        inference_time = (time.time() - inference_start) * 1000  # ms
        protocol_used = "gRPC" if triton_client.use_grpc else "HTTP"
        logger.info(f"Triton ({protocol_used}) inference completed in {inference_time:.2f}ms")
        
        # Save detections to database
        for detection in detections:
            object_id = str(uuid.uuid4())
            db_client.create_circular_object(
                object_id=object_id,
                image_id=image_id,
                bbox=detection["bbox"],
                centroid=detection["centroid"],
                radius=detection["radius"],
                confidence=detection["confidence"]
            )
        
        # Create visualization in storage path
        storage_path = Path(settings.storage_path)
        visualizations_path = storage_path / "visualizations"
        visualizations_path.mkdir(parents=True, exist_ok=True)
        viz_path = visualizations_path / f"{image_id}_annotated.jpg"
        logger.info(f"Visualization path: {viz_path}")
        create_visualization(image_path, detections, viz_path)
        
        # Upload visualization to storage (S3 or local)
        viz_url = storage_manager.save_visualization(viz_path, image_id)
        logger.info(f"Visualization saved: {viz_url}")
        
        # Cleanup local visualization if uploaded to S3
        if settings.use_s3 and viz_path.exists():
            viz_path.unlink()
        
        # Create mask in storage path
        masks_path = storage_path / "masks"
        masks_path.mkdir(parents=True, exist_ok=True)
        mask_path = masks_path / f"{image_id}_mask.png"
        create_mask(image_path, detections, mask_path)
        
        # Upload mask to storage (S3 or local)
        mask_url = storage_manager.save_mask(mask_path, image_id)
        logger.info(f"Mask saved: {mask_url}")
        
        # Cleanup local mask if uploaded to S3
        if settings.use_s3 and mask_path.exists():
            mask_path.unlink()
        
        # Cleanup temp image if downloaded from S3
        if settings.use_s3 and image_path.exists() and image_path.is_file():
            try:
                image_path.unlink()
            except Exception as e:
                logger.warning(f"Could not cleanup temp image: {e}")
        
        # Update status to completed
        db_client.update_image_status(
            image_id,
            ImageStatus.COMPLETED,
            object_count=len(detections)
        )
        
        logger.info(f"Detection completed for {image_id}: {len(detections)} objects found")
        
        return {
            "message": "Detection completed",
            "image_id": image_id,
            "status": "completed",
            "object_count": len(detections),
            "detections": detections,
            "visualization_url": viz_url,
            "mask_url": mask_url,
            "backend": "Triton",
            "protocol": protocol_used,
            "inference_time_ms": round(inference_time, 2)
        }
        
    except Exception as e:
        logger.error(f"Error during detection: {e}")
        db_client.update_image_status(image_id, ImageStatus.FAILED)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Detection failed: {str(e)}"
        )


@router.get("/images/{image_id}/objects", response_model=CircularObjectListResponse)
async def list_objects(image_id: str):
    """
    Get all detected circular objects for an image
    """
    # Check if image exists
    image_record = db_client.get_image_record(image_id)
    if not image_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image not found: {image_id}"
        )
    
    # Get all objects for this image
    object_records = db_client.get_objects_by_image(image_id)
    
    # Convert to schema
    objects = []
    for record in object_records:
        obj = CircularObject(
            id=record.id,
            image_id=record.image_id,
            bounding_box=BoundingBox(
                x_min=record.bbox_x_min,
                y_min=record.bbox_y_min,
                x_max=record.bbox_x_max,
                y_max=record.bbox_y_max
            ),
            centroid=(record.centroid_x, record.centroid_y),
            radius=record.radius,
            confidence=record.confidence,
            created_at=record.created_at
        )
        objects.append(obj)
    
    return CircularObjectListResponse(
        image_id=image_id,
        objects=objects,
        total_count=len(objects)
    )


@router.get("/objects/{object_id}", response_model=CircularObjectDetailResponse)
async def get_object_detail(object_id: str):
    """
    Get detailed information about a specific circular object
    
    - **object_id**: ID of the detected object
    - Returns bounding box, centroid, radius, and confidence
    """
    # Get object from database
    object_record = db_client.get_object_by_id(object_id)
    
    if not object_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Object not found: {object_id}"
        )
    
    # Get image info
    image_record = db_client.get_image_record(object_record.image_id)
    
    # Create response
    obj = CircularObject(
        id=object_record.id,
        image_id=object_record.image_id,
        bounding_box=BoundingBox(
            x_min=object_record.bbox_x_min,
            y_min=object_record.bbox_y_min,
            x_max=object_record.bbox_x_max,
            y_max=object_record.bbox_y_max
        ),
        centroid=(object_record.centroid_x, object_record.centroid_y),
        radius=object_record.radius,
        confidence=object_record.confidence,
        created_at=object_record.created_at
    )
    
    return CircularObjectDetailResponse(
        object=obj,
        image_filename=image_record.filename,
        image_dimensions=(image_record.width, image_record.height)
    )


@router.get("/images/{image_id}/visualization")
async def get_visualization(image_id: str):
    """
    Get URL/path to annotated image with detections drawn
    """
    # Check if image exists
    image_record = db_client.get_image_record(image_id)
    if not image_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image not found: {image_id}"
        )
    
    # Get visualization URL from storage manager
    try:
        viz_url = storage_manager.get_visualization_url(image_id)
        
        # Check if file exists (for local storage)
        if not settings.use_s3:
            viz_path = Path(viz_url)
            if not viz_path.exists():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Visualization not found. Run detection first."
                )
        
        return {
            "image_id": image_id,
            "visualization_url": viz_url,
            "message": "Visualization available"
        }
    except Exception as e:
        logger.error(f"Error getting visualization URL: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visualization not found. Run detection first."
        )


@router.get("/images/{image_id}/mask")
async def get_mask(image_id: str):
    """
    Get URL/path to binary mask of detected objects
    """
    # Check if image exists
    image_record = db_client.get_image_record(image_id)
    if not image_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image not found: {image_id}"
        )
    
    # Get mask URL from storage manager
    try:
        mask_url = storage_manager.get_mask_url(image_id)
        
        # Check if file exists (for local storage)
        if not settings.use_s3:
            mask_path = Path(mask_url)
            if not mask_path.exists():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Mask not found. Run detection first."
                )
        
        return {
            "image_id": image_id,
            "mask_url": mask_url,
            "message": "Mask available"
        }
    except Exception as e:
        logger.error(f"Error getting mask URL: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mask not found. Run detection first."
        )


@router.post("/images/detect-and-overlay")
async def detect_and_overlay(
    request: Request,
    file: UploadFile = File(..., description="Image file to upload and process")
):
    """
    Complete workflow: Upload image, run detection, create and return overlay image
    """
    # Step 1: Validate and upload image
    file_extension = Path(file.filename).suffix.lower().strip('.')
    if file_extension not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed: {settings.allowed_extensions}"
        )
    
    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)
    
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
        # Upload image
        logger.info(f"Uploading image: {file.filename}")
        image_id, public_url, metadata = storage_manager.save_image(
            file.file,
            file.filename
        )
        
        if not public_url:
            raise ValueError("Failed to get public URL for uploaded image")
        
        # Create database record
        db_client.create_image_record(
            image_id=image_id,
            filename=file.filename,
            file_path=public_url,
            file_size=file_size,
            width=metadata.get("width", 0),
            height=metadata.get("height", 0),
            format=metadata.get("format", "unknown")
        )
        
        logger.info(f"Image uploaded: {image_id}")
        
        # Step 2: Run detection
        # Check Triton availability
        if not triton_client.check_and_refresh():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Triton Inference Server is not available. Start Triton with: make triton-start"
            )
        
        # Protocol override
        protocol_header = request.headers.get("X-Triton-Protocol", "").lower()
        use_grpc = None
        if protocol_header and protocol_header in ["grpc", "http"]:
            use_grpc = protocol_header == "grpc"
            if use_grpc is not None:
                triton_client.protocol = "grpc" if use_grpc else "http"
                triton_client.use_grpc = use_grpc
                if use_grpc:
                    triton_client.client = triton_client.grpc_client
                else:
                    triton_client.client = triton_client.http_client
        
        # Update status to processing
        db_client.update_image_status(image_id, ImageStatus.PROCESSING)
        
        # Get image path for processing
        file_path_str = public_url
        if '?' in file_path_str:
            file_path_str = file_path_str.split('?')[0]
        
        if '.' in file_path_str:
            file_extension_dot = '.' + file_path_str.split('.')[-1].lower()
            if len(file_extension_dot) > 6 or file_extension_dot not in ['.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp']:
                file_extension_dot = '.jpg'
        else:
            file_extension_dot = '.jpg'
        
        image_path = storage_manager.get_temp_path_for_processing(image_id, file_extension_dot)
        
        if not image_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Image file not found: {image_path}"
            )
        
        # Run detection
        logger.info(f"Running detection for image: {image_id}")
        inference_start = time.time()
        detections = triton_client.detect(image_path)
        inference_time = (time.time() - inference_start) * 1000
        protocol_used = "gRPC" if triton_client.use_grpc else "HTTP"
        logger.info(f"Detection completed in {inference_time:.2f}ms ({protocol_used})")
        
        # Save detections to database
        for detection in detections:
            object_id = str(uuid.uuid4())
            db_client.create_circular_object(
                object_id=object_id,
                image_id=image_id,
                bbox=detection["bbox"],
                centroid=detection["centroid"],
                radius=detection["radius"],
                confidence=detection["confidence"]
            )
        
        # Create visualization and mask
        storage_path = Path(settings.storage_path)
        visualizations_path = storage_path / "visualizations"
        visualizations_path.mkdir(parents=True, exist_ok=True)
        viz_path = visualizations_path / f"{image_id}_annotated.jpg"
        create_visualization(image_path, detections, viz_path)
        viz_url = storage_manager.save_visualization(viz_path, image_id)
        
        masks_path = storage_path / "masks"
        masks_path.mkdir(parents=True, exist_ok=True)
        mask_path = masks_path / f"{image_id}_mask.png"
        create_mask(image_path, detections, mask_path)
        mask_url = storage_manager.save_mask(mask_path, image_id)
        
        # Step 3: Create overlay image
        overlays_path = storage_path / "overlays"
        overlays_path.mkdir(parents=True, exist_ok=True)
        overlay_path = overlays_path / f"{image_id}_overlay.jpg"
        
        logger.info(f"Creating overlay image: {overlay_path}")
        create_overlay_image(
            image_path=image_path,
            mask_path=mask_path,
            output_path=overlay_path,
            overlay_alpha=0.5
        )
        
        # Save overlay to storage
        overlay_url = storage_manager.save_overlay(overlay_path, image_id)
        
        # Update status to completed
        db_client.update_image_status(
            image_id,
            ImageStatus.COMPLETED,
            object_count=len(detections)
        )
        
        # Cleanup temp files if S3 is used
        if settings.use_s3:
            for temp_file in [image_path, viz_path, mask_path]:
                if temp_file.exists():
                    try:
                        temp_file.unlink()
                    except Exception as e:
                        logger.warning(f"Could not cleanup temp file {temp_file}: {e}")
        
        logger.info(f"Complete workflow finished for {image_id}: {len(detections)} objects found")
        
        # Step 4: Return overlay image
        if settings.use_s3:
            # Return JSON with URL if S3 is used
            return JSONResponse(
                content={
                    "message": "Detection and overlay completed",
                    "image_id": image_id,
                    "status": "completed",
                    "object_count": len(detections),
                    "overlay_url": overlay_url,
                    "visualization_url": viz_url,
                    "mask_url": mask_url,
                    "inference_time_ms": round(inference_time, 2),
                    "protocol": protocol_used
                },
                headers={
                    "X-Image-Id": image_id,
                    "X-Object-Count": str(len(detections))
                }
            )
        else:
            # Return file directly if local storage
            if not overlay_path.exists():
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create overlay image"
                )
            
            return FileResponse(
                path=str(overlay_path),
                media_type="image/jpeg",
                filename=f"{image_id}_overlay.jpg",
                headers={
                    "X-Image-Id": image_id,
                    "X-Object-Count": str(len(detections)),
                    "X-Inference-Time-Ms": str(round(inference_time, 2))
                }
            )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in detect-and-overlay workflow: {e}", exc_info=True)
        # Update status to failed if image_id was created
        if 'image_id' in locals():
            try:
                db_client.update_image_status(image_id, ImageStatus.FAILED)
            except:
                pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in detect-and-overlay workflow: {str(e)}"
        )


@router.get("/images/{image_id}/overlay")
async def get_overlay_image(image_id: str):
    """
    Get combined overlay image showing original image with mask overlay
    """
    from fastapi.responses import FileResponse, StreamingResponse
    from io import BytesIO
    
    # Check if image exists
    image_record = db_client.get_image_record(image_id)
    if not image_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Image not found: {image_id}"
        )
    
    # Check if detection has been run
    if image_record.status != ImageStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Detection not completed for image {image_id}. Run detection first."
        )
    
    try:
        # Get original image and mask paths
        # Extract extension from file_path
        file_path_str = image_record.file_path
        if '?' in file_path_str:
            file_path_str = file_path_str.split('?')[0]
        
        if '.' in file_path_str:
            file_extension = '.' + file_path_str.split('.')[-1].lower()
            if len(file_extension) > 6 or file_extension not in ['.jpg', '.jpeg', '.png', '.bmp']:
                file_extension = '.jpg'
        else:
            file_extension = '.jpg'
        
        # Get local paths for processing
        original_image_path = storage_manager.get_temp_path_for_processing(image_id, file_extension)
        
        # Get mask path
        storage_path = Path(settings.storage_path)
        masks_path = storage_path / "masks"
        mask_path = masks_path / f"{image_id}_mask.png"
        
        # Download mask if needed (from S3)
        if settings.use_s3:
            if not mask_path.exists():
                from src.circular_detector.storage.s3_adapter import s3_storage_adapter
                from src.circular_detector.clients.s3_client import s3_client
                s3_key = s3_storage_adapter.get_s3_key(f"{image_id}_mask.png", "masks")
                masks_path.mkdir(parents=True, exist_ok=True)
                s3_client.download_file(s3_key, mask_path)
        
        if not mask_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mask not found. Run detection first."
            )
        
        # Create overlay image
        overlays_path = storage_path / "overlays"
        overlay_path = overlays_path / f"{image_id}_overlay.jpg"
        
        # Create overlay if it doesn't exist or force recreation
        if not overlay_path.exists():
            create_overlay_image(
                original_image_path,
                mask_path,
                overlay_path,
                overlay_alpha=0.5  # 50% transparency for mask
            )
        
        # If S3 is used, upload overlay and return URL
        if settings.use_s3:
            overlay_url = storage_manager.save_overlay(overlay_path, image_id)
            # Return redirect to URL or file response
            return {
                "image_id": image_id,
                "overlay_url": overlay_url,
                "message": "Overlay image available"
            }
        else:
            # Return file directly
            if not overlay_path.exists():
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create overlay image"
                )
            
            return FileResponse(
                path=str(overlay_path),
                media_type="image/jpeg",
                filename=f"{image_id}_overlay.jpg"
            )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating overlay image: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating overlay image: {str(e)}"
        )