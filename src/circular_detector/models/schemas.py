"""
Data models for API
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Tuple
from datetime import datetime
from enum import Enum


class ImageStatus(str, Enum):
    """Image processing status"""
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class BoundingBox(BaseModel):
    """Bounding box coordinates"""
    x_min: float = Field(..., description="Minimum x coordinate")
    y_min: float = Field(..., description="Minimum y coordinate")
    x_max: float = Field(..., description="Maximum x coordinate")
    y_max: float = Field(..., description="Maximum y coordinate")
    
    @property
    def width(self) -> float:
        return self.x_max - self.x_min
    
    @property
    def height(self) -> float:
        return self.y_max - self.y_min


class CircularObject(BaseModel):
    """Circular object detected in image"""
    id: str = Field(..., description="Unique identifier for the object")
    image_id: str = Field(..., description="Reference to parent image")
    bounding_box: BoundingBox
    centroid: Tuple[float, float] = Field(..., description="Center point (x, y)")
    radius: float = Field(..., description="Radius of the circular object")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Detection confidence score")
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ImageMetadata(BaseModel):
    """Image metadata"""
    id: str = Field(..., description="Unique image identifier")
    filename: str
    file_path: str
    file_size: int
    width: int
    height: int
    format: str
    status: ImageStatus = ImageStatus.UPLOADED
    object_count: int = 0
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)
    processed_at: Optional[datetime] = None


class ImageUploadResponse(BaseModel):
    """Response for image upload"""
    image_id: str
    filename: str
    file_size: int
    url: Optional[str] = Field(None, description="Public URL to the uploaded image (S3 or local)")
    message: str = "Image uploaded successfully"
    status: ImageStatus = ImageStatus.UPLOADED


class CircularObjectListResponse(BaseModel):
    """Response for listing circular objects"""
    image_id: str
    objects: List[CircularObject]
    total_count: int


class CircularObjectDetailResponse(BaseModel):
    """Detailed response for a specific circular object"""
    object: CircularObject
    image_filename: str
    image_dimensions: Tuple[int, int]


class HealthResponse(BaseModel):
    """Health check response"""
    status: str
    service: str
    version: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ErrorResponse(BaseModel):
    """Error response"""
    error: str
    detail: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

