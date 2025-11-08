"""
Unified Storage Manager - Facade pattern for storage operations
"""
import logging
from pathlib import Path
from typing import BinaryIO, Tuple

from src.circular_detector.config.settings import settings
from src.circular_detector.storage.s3_adapter import s3_storage_adapter
from src.circular_detector.storage.local import local_storage

logger = logging.getLogger(__name__)


class StorageManager:
    """
    Unified storage manager
    """
    
    def __init__(self):
        self.use_s3 = settings.use_s3 and s3_storage_adapter.s3_client.is_enabled()
        
        if self.use_s3:
            logger.info("Using S3 storage for artifacts")
            self.storage_adapter = s3_storage_adapter
        else:
            logger.info("Using local storage for artifacts")
            self.storage_adapter = local_storage
    
    def save_image(self, file: BinaryIO, filename: str) -> Tuple[str, str, dict]:
        """
        Save uploaded image
        """
        if self.use_s3:
            return self.storage_adapter.save_image(file, filename)
        else:
            # Local storage
            image_id, file_path, metadata = self.storage_adapter.save_image(file, filename)
            public_url = str(file_path)
            return image_id, public_url, metadata
    
    def save_visualization(self, image_path: Path, image_id: str) -> str:
        """
        Save visualization (annotated image)
        """
        if self.use_s3:
            return self.storage_adapter.save_visualization(image_path, image_id)
        else:
            # Already saved locally
            return str(image_path)
    
    def save_mask(self, mask_path: Path, image_id: str) -> str:
        """
        Save mask image
        """
        if self.use_s3:
            return self.storage_adapter.save_mask(mask_path, image_id)
        else:
            # Already saved locally
            return str(mask_path)
    
    def save_overlay(self, overlay_path: Path, image_id: str) -> str:
        """
        Save overlay image (original + mask combined)
        """
        if self.use_s3:
            return self.storage_adapter.save_overlay(overlay_path, image_id)
        else:
            # Already saved locally
            return str(overlay_path)
    
    def get_image_url(self, image_id: str, extension: str = ".jpg") -> str:
        """Get public URL for image"""
        if self.use_s3:
            return self.storage_adapter.get_image_url(image_id, extension)
        else:
            path = self.storage_adapter.get_image_path(image_id, extension)
            return str(path)
    
    def get_visualization_url(self, image_id: str) -> str:
        """Get public URL for visualization"""
        if self.use_s3:
            return self.storage_adapter.get_visualization_url(image_id)
        else:
            path = self.storage_adapter.get_visualization_path(image_id)
            return str(path)
    
    def get_mask_url(self, image_id: str) -> str:
        """Get public URL for mask"""
        if self.use_s3:
            return self.storage_adapter.get_mask_url(image_id)
        else:
            path = self.storage_adapter.get_mask_path(image_id)
            return str(path)
    
    def get_overlay_url(self, image_id: str) -> str:
        """Get public URL for overlay"""
        if self.use_s3:
            return self.storage_adapter.get_overlay_url(image_id)
        else:
            path = self.storage_adapter.get_overlay_path(image_id)
            return str(path)
    
    def get_temp_path_for_processing(self, image_id: str, extension: str = ".jpg") -> Path:
        """
        Get local path for processing
        """
        if self.use_s3:
            return self.storage_adapter.get_temp_path_for_processing(image_id, extension)
        else:
            # Already local
            return self.storage_adapter.get_image_path(image_id, extension)
    
    def delete_image(self, image_id: str, extension: str = ".jpg"):
        """Delete image and associated files"""
        if self.use_s3:
            self.storage_adapter.delete_image(image_id, extension)
        else:
            # Delete locally
            self.storage_adapter.delete_image(image_id, extension)


# Singleton instance
storage_manager = StorageManager()

