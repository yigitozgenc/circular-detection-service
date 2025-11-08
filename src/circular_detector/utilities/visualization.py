"""
Visualization utilities for detection results
"""
import logging
from pathlib import Path
from typing import List
from PIL import Image, ImageDraw
import cv2
import numpy as np

logger = logging.getLogger(__name__)


def create_visualization(
    image_path: Path,
    detections: List[dict],
    output_path: Path
) -> Path:
    """
    Create annotated image with detections
    """
    try:
        # Load image
        image = Image.open(image_path)
        draw = ImageDraw.Draw(image)
        
        # Draw each detection
        for detection in detections:
            bbox = detection["bbox"]
            centroid = detection["centroid"]
            radius = detection["radius"]
            confidence = detection["confidence"]
            
            # Draw bounding box
            draw.rectangle(
                [bbox["x_min"], bbox["y_min"], bbox["x_max"], bbox["y_max"]],
                outline="red",
                width=3
            )
            
            # Draw circle (approximate)
            bbox_center_x = (bbox["x_min"] + bbox["x_max"]) / 2
            bbox_center_y = (bbox["y_min"] + bbox["y_max"]) / 2
            
            # Draw circle outline
            draw.ellipse(
                [
                    bbox_center_x - radius,
                    bbox_center_y - radius,
                    bbox_center_x + radius,
                    bbox_center_y + radius
                ],
                outline="green",
                width=2
            )
            
            # Draw centroid
            draw.ellipse(
                [centroid[0] - 3, centroid[1] - 3, centroid[0] + 3, centroid[1] + 3],
                fill="blue",
                outline="blue"
            )
            
            # Draw confidence text
            text = f"{confidence:.2f}"
            draw.text(
                (bbox["x_min"], bbox["y_min"] - 15),
                text,
                fill="red"
            )
        
        # Save annotated image
        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(output_path)
        logger.info(f"Visualization saved to: {output_path}")
        
        return output_path
        
    except Exception as e:
        logger.error(f"Error creating visualization: {e}")
        raise


def create_mask(
    image_path: Path,
    detections: List[dict],
    output_path: Path
) -> Path:
    """
    Create binary mask of detected objects
    """
    try:
        # Load image to get dimensions
        image = Image.open(image_path)
        width, height = image.size
        
        # Create blank mask (black background)
        mask = np.zeros((height, width), dtype=np.uint8)
        
        # Draw each detection as white circle
        for detection in detections:
            centroid = detection["centroid"]
            radius = detection["radius"]
            
            # Draw filled circle
            cv2.circle(
                mask,
                (int(centroid[0]), int(centroid[1])),
                int(radius),
                255,  # White
                -1  # Filled
            )
        
        # Save mask
        output_path.parent.mkdir(parents=True, exist_ok=True)
        mask_image = Image.fromarray(mask)
        mask_image.save(output_path)
        logger.info(f"Mask saved to: {output_path}")
        
        return output_path
        
    except Exception as e:
        logger.error(f"Error creating mask: {e}")
        raise


def create_overlay_image(
    image_path: Path,
    mask_path: Path,
    output_path: Path,
    overlay_alpha: float = 0.5
) -> Path:
    """
    Create an overlay image combining original image and mask in the same display window
    """
    try:
        original_image = Image.open(image_path).convert("RGB")
        
        # Load mask
        mask_image = Image.open(mask_path).convert("L")  # Grayscale
        
        # Resize mask to match original image if needed
        if mask_image.size != original_image.size:
            mask_image = mask_image.resize(original_image.size, Image.Resampling.LANCZOS)
        
        # Convert mask to RGB with green color for overlay
        mask_rgb = Image.new("RGB", mask_image.size, (0, 255, 0))  # Green mask
        
        # Create overlay by blending original and colored mask
        overlay = Image.blend(original_image, mask_rgb, overlay_alpha)
        
        # Apply mask: only show overlay where mask is white (detected areas)
        # Create alpha channel from mask
        mask_array = np.array(mask_image)
        mask_array = mask_array.astype(np.float32) / 255.0  # Normalize to 0-1
        
        # Blend: original * (1 - mask_alpha) + overlay * mask_alpha
        original_array = np.array(original_image).astype(np.float32)
        overlay_array = np.array(overlay).astype(np.float32)
        
        # Apply mask transparency
        for i in range(3):  # RGB channels
            overlay_array[:, :, i] = (
                original_array[:, :, i] * (1 - mask_array * overlay_alpha) +
                overlay_array[:, :, i] * mask_array * overlay_alpha
            )
        
        # Convert back to Image and save
        result_image = Image.fromarray(overlay_array.astype(np.uint8))
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        result_image.save(output_path, quality=95)
        logger.info(f"Overlay image saved to: {output_path}")
        
        return output_path
        
    except Exception as e:
        logger.error(f"Error creating overlay image: {e}")
        raise

