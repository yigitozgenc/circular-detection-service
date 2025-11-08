"""
S3 Storage Adapter - Storage abstraction over S3 client
"""
import logging
from pathlib import Path
from typing import BinaryIO, Tuple
from PIL import Image
import uuid

from src.circular_detector.config.settings import settings
from src.circular_detector.clients.s3_client import s3_client

logger = logging.getLogger(__name__)


class S3StorageAdapter:
    """Storage adapter that uses S3 client for S3 operations"""
    
    def __init__(self):
        self.s3_client = s3_client
        self.bucket_name = settings.s3_bucket_name
        self.s3_prefix = settings.s3_prefix
        
        logger.info("S3StorageAdapter initialized")
    
    def get_s3_key(self, filename: str, file_type: str = "images") -> str:
        """Generate S3 key for file"""
        return f"{self.s3_prefix}/{file_type}/{filename}"
    
    def _get_s3_key(self, filename: str, file_type: str = "images") -> str:
        """Generate S3 key for file (private alias for backward compatibility)"""
        return self.get_s3_key(filename, file_type)
    
    def save_image(self, file: BinaryIO, filename: str) -> Tuple[str, str, dict]:
        """
        Save uploaded image to S3
        """
        # Generate unique ID
        image_id = str(uuid.uuid4())
        
        # Get extension
        extension = Path(filename).suffix.lower() or ".jpg"
        
        # S3 key
        s3_key = self._get_s3_key(f"{image_id}{extension}", "images")
        
        # Get metadata first (need to read file)
        storage_path = Path(settings.storage_path)
        temp_upload_path = storage_path / "temp_uploads"
        temp_upload_path.mkdir(parents=True, exist_ok=True)
        temp_path = temp_upload_path / f"{image_id}{extension}"
        
        try:
            # Save temporarily to read metadata and upload
            file.seek(0)  # Ensure we're at the beginning
            temp_path.write_bytes(file.read())
            
            # Get metadata
            metadata = self._get_image_metadata(temp_path)
            
            # Upload to S3
            with open(temp_path, 'rb') as f:
                try:
                    public_url = self.s3_client.upload_file_from_obj(
                        f,
                        s3_key,
                        content_type=f'image/{extension[1:]}',
                        metadata={
                            'filename': filename,
                            'image_id': image_id
                        }
                    )
                except Exception as upload_error:
                    logger.error(f"Failed to upload image to S3: {upload_error}")
                    raise ValueError(
                        f"Failed to upload image to S3 (bucket: {self.bucket_name}, key: {s3_key}): {upload_error}"
                    )
            
            if not public_url:
                raise ValueError(f"Failed to get URL for uploaded image: {s3_key}")
            
            logger.info(f"Image saved to S3: {s3_key}, URL: {public_url}")
            return image_id, public_url, metadata
            
        finally:
            # Cleanup temp file
            if temp_path.exists():
                temp_path.unlink()
    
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
    
    def save_visualization(self, image_path: Path, image_id: str) -> str:
        """Save visualization (annotated image) to S3"""
        s3_key = self._get_s3_key(f"{image_id}_annotated.jpg", "visualizations")
        public_url = self.s3_client.upload_file_from_path(
            image_path,
            s3_key,
        )
        if not public_url:
            raise ValueError(f"Failed to upload visualization to S3: {s3_key}")
        logger.info(f"Visualization saved to S3: {s3_key}")
        return public_url
    
    def save_mask(self, mask_path: Path, image_id: str) -> str:
        """Save mask image to S3"""
        s3_key = self._get_s3_key(f"{image_id}_mask.png", "masks")
        public_url = self.s3_client.upload_file_from_path(
            mask_path,
            s3_key,
        )
        if not public_url:
            raise ValueError(f"Failed to upload mask to S3: {s3_key}")
        logger.info(f"Mask saved to S3: {s3_key}")
        return public_url
    
    def save_overlay(self, overlay_path: Path, image_id: str) -> str:
        """Save overlay image to S3"""
        s3_key = self._get_s3_key(f"{image_id}_overlay.jpg", "overlays")
        public_url = self.s3_client.upload_file_from_path(
            overlay_path,
            s3_key,
        )
        if not public_url:
            raise ValueError(f"Failed to upload overlay to S3: {s3_key}")
        logger.info(f"Overlay saved to S3: {s3_key}")
        return public_url
    
    def get_image_url(self, image_id: str, extension: str = ".jpg") -> str:
        """Get public URL for image"""
        s3_key = self._get_s3_key(f"{image_id}{extension}", "images")
        return self.s3_client.get_s3_url(s3_key)
    
    def get_visualization_url(self, image_id: str) -> str:
        """Get public URL for visualization"""
        s3_key = self._get_s3_key(f"{image_id}_annotated.jpg", "visualizations")
        return self.s3_client.get_s3_url(s3_key)
    
    def get_mask_url(self, image_id: str) -> str:
        """Get public URL for mask"""
        s3_key = self._get_s3_key(f"{image_id}_mask.png", "masks")
        return self.s3_client.get_s3_url(s3_key)
    
    def get_overlay_url(self, image_id: str) -> str:
        """Get public URL for overlay"""
        s3_key = self._get_s3_key(f"{image_id}_overlay.jpg", "overlays")
        return self.s3_client.get_s3_url(s3_key)
    
    def get_temp_path_for_processing(self, image_id: str, extension: str = ".jpg") -> Path:
        """
        Get local path for processing
        """
        storage_path = Path(settings.storage_path)
        temp_images_path = storage_path / "temp_images"
        temp_images_path.mkdir(parents=True, exist_ok=True)
        local_path = temp_images_path / f"{image_id}{extension}"
        
        s3_key = self._get_s3_key(f"{image_id}{extension}", "images")
        
        # Download from MinIO/S3
        success = self.s3_client.download_file(s3_key, local_path)
        if not success:
            raise FileNotFoundError(
                f"Failed to download image from S3: {s3_key}. "
                f"Image may not exist in MinIO/S3 storage."
            )
        
        if not local_path.exists():
            raise FileNotFoundError(
                f"Downloaded file does not exist: {local_path}"
            )
        
        logger.info(f"Downloaded image from S3 for processing: {s3_key} -> {local_path}")
        return local_path
    
    def delete_image(self, image_id: str, extension: str = ".jpg"):
        """Delete image and associated files from S3"""
        # Delete from S3
        self.s3_client.delete_file(self._get_s3_key(f"{image_id}{extension}", "images"))
        self.s3_client.delete_file(self._get_s3_key(f"{image_id}_annotated.jpg", "visualizations"))
        self.s3_client.delete_file(self._get_s3_key(f"{image_id}_mask.png", "masks"))
        self.s3_client.delete_file(self._get_s3_key(f"{image_id}_overlay.jpg", "overlays"))


# Singleton instance
s3_storage_adapter = S3StorageAdapter()

