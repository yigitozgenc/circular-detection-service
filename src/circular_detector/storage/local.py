"""
Local Filesystem Storage - Handles local file operations
"""
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO, Tuple, Optional
from PIL import Image
import logging

from src.circular_detector.config.settings import settings

logger = logging.getLogger(__name__)


class LocalStorage:
    """Handles local filesystem storage operations"""
    
    def __init__(self, storage_path: Path = None):
        self.storage_path = storage_path or settings.storage_path
        self.images_path = self.storage_path / "images"
        self.masks_path = self.storage_path / "masks"
        self.visualizations_path = self.storage_path / "visualizations"
        self.overlays_path = self.storage_path / "overlays"
        
        # Create directories
        self.images_path.mkdir(parents=True, exist_ok=True)
        self.masks_path.mkdir(parents=True, exist_ok=True)
        self.visualizations_path.mkdir(parents=True, exist_ok=True)
        self.overlays_path.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"LocalStorage initialized: {self.storage_path}")
    
    def save_image(self, file: BinaryIO, filename: str) -> Tuple[str, Path, dict]:
        """
        Save uploaded image to local storage
        
        Args:
            file: File object (BinaryIO)
            filename: Original filename
            
        Returns:
            Tuple of (image_id, local_path, metadata)
        """
        # Generate unique ID
        image_id = str(uuid.uuid4())
        
        # Get file extension
        extension = Path(filename).suffix.lower()
        if not extension:
            extension = ".jpg"
        
        file_path = self.images_path / f"{image_id}{extension}"
        
        try:
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file, buffer)
        except Exception as e:
            logger.error(f"Error saving file: {e}")
            raise
        
        # Get image metadata
        metadata = self._get_image_metadata(file_path)
        
        logger.info(f"Image saved locally: {image_id} -> {file_path}")
        
        return image_id, file_path, metadata
    
    def _get_image_metadata(self, file_path: Path) -> dict:
        """Extract image metadata"""
        try:
            with Image.open(file_path) as img:
                return {
                    "width": img.width,
                    "height": img.height,
                    "format": img.format,
                    "mode": img.mode
                }
        except Exception as e:
            logger.error(f"Error reading image metadata: {e}")
            return {}
    
    def get_image_path(self, image_id: str, extension: str = ".jpg") -> Path:
        """Get path to image file"""
        return self.images_path / f"{image_id}{extension}"
    
    def delete_image(self, image_id: str, extension: str = ".jpg") -> bool:
        """Delete image from local storage"""
        file_path = self.images_path / f"{image_id}{extension}"
        success = True
        
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info(f"Image deleted locally: {image_id}")
        except Exception as e:
            logger.error(f"Error deleting local image {image_id}: {e}")
            success = False
        
        return success
    
    def image_exists(self, image_id: str, extension: str = ".jpg") -> bool:
        """Check if image exists in local storage"""
        local_path = self.images_path / f"{image_id}{extension}"
        return local_path.exists()
    
    def save_mask(self, mask_image: Image.Image, image_id: str) -> Path:
        """Save mask image to local storage"""
        mask_path = self.masks_path / f"{image_id}_mask.png"
        mask_image.save(mask_path)
        logger.info(f"Mask saved locally: {mask_path}")
        return mask_path
    
    def get_mask_path(self, image_id: str) -> Path:
        """Get path to mask file"""
        return self.masks_path / f"{image_id}_mask.png"
    
    def get_visualization_path(self, image_id: str) -> Path:
        """Get path to visualization file"""
        return self.visualizations_path / f"{image_id}_annotated.jpg"
    
    def get_overlay_path(self, image_id: str) -> Path:
        """Get path to overlay file"""
        return self.overlays_path / f"{image_id}_overlay.jpg"


# Singleton instance
local_storage = LocalStorage()

