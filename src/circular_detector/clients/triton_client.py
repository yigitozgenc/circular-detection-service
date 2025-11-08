"""
Triton Inference Server Client for YOLO Detection (Segmentation Model)
"""
import logging
import numpy as np
from pathlib import Path
from typing import List, Optional, Tuple
import cv2
from PIL import Image

from src.circular_detector.config.settings import settings

logger = logging.getLogger(__name__)


class TritonClient:
    """Client for Triton Inference Server - Supports HTTP and gRPC"""
    
    def __init__(self, url: str = None, grpc_url: str = None, model_name: str = None, protocol: str = None):
        self.http_url = url or settings.triton_url
        self.grpc_url = grpc_url or settings.triton_grpc_url
        self.model_name = model_name or settings.triton_model_name
        self.protocol = protocol or settings.triton_protocol
        self.client = None
        self.http_client = None
        self.grpc_client = None
        self.is_available = False
        self.use_grpc = self.protocol.lower() == "grpc"
        
        self.input_name = "images"
        self.output_name = "output0"
        self.input_shape = (1, 3, 640, 640) 
        self._initialize_clients()
    
    def _initialize_clients(self):
        """Initialize Triton clients (both HTTP and gRPC)"""
        try:
            import tritonclient.http as httpclient
            import tritonclient.grpc as grpcclient
            from tritonclient import utils as triton_utils
            
            self.http_client = httpclient.InferenceServerClient(
                url=self.http_url,
                verbose=False
            )
            
            if self.use_grpc:
                self.grpc_client = grpcclient.InferenceServerClient(
                    url=self.grpc_url,
                    verbose=False
                )
                self.client = self.grpc_client
                primary_url = self.grpc_url
                primary_protocol = "gRPC"
            else:
                self.client = self.http_client
                primary_url = self.http_url
                primary_protocol = "HTTP"
            
            if not self.client.is_server_ready():
                logger.warning(f"Triton server not ready at {primary_url} ({primary_protocol})")
                if self.use_grpc and self.http_client.is_server_ready():
                    logger.info("gRPC not available, falling back to HTTP")
                    self.client = self.http_client
                    self.use_grpc = False
                    primary_protocol = "HTTP"
                    primary_url = self.http_url
                else:
                    self.is_available = False
                    return
            
            if not self.client.is_model_ready(self.model_name):
                logger.warning(f"Model '{self.model_name}' not ready in Triton server")
                self.is_available = False
                return
            
            model_metadata = self.client.get_model_metadata(self.model_name)
            if hasattr(model_metadata, "inputs"):
                if len(model_metadata.inputs) > 0:
                    self.input_name = model_metadata.inputs[0].name
                if len(model_metadata.outputs) > 0:
                    self.output_name = model_metadata.outputs[0].name
            else:  # Old Triton client (dict-based)
                if len(model_metadata["inputs"]) > 0:
                    self.input_name = model_metadata["inputs"][0]["name"]
                if len(model_metadata["outputs"]) > 0:
                    self.output_name = model_metadata["outputs"][0]["name"]
            
            self.is_available = True
            logger.info(f"Triton client initialized: {primary_url} ({primary_protocol}), model: {self.model_name}")
            
        except ImportError:
            logger.warning("tritonclient not installed. Run: uv add tritonclient[all]")
            logger.warning("Falling back to direct YOLO inference")
            self.is_available = False
        except Exception as e:
            logger.warning(f"Error initializing Triton client: {e}")
            logger.warning("Falling back to direct YOLO inference")
            self.is_available = False
    
    def preprocess_image(self, image_path: Path) -> Tuple[np.ndarray, Tuple[int, int], float, Tuple[int, int]]:
        """
        Preprocess image for YOLO/Triton inference with letterbox
        """
        image = cv2.imread(str(image_path))
        if image is None:
            raise ValueError(f"Could not load image: {image_path}")
        
        original_h, original_w = image.shape[:2]
        target_size = 640
        
        scale = target_size / max(original_h, original_w)
        new_w = int(original_w * scale)
        new_h = int(original_h * scale)
        
        image_resized = cv2.resize(image, (new_w, new_h))
        
        top = (target_size - new_h) // 2
        bottom = target_size - new_h - top
        left = (target_size - new_w) // 2
        right = target_size - new_w - left
        
        image_padded = cv2.copyMakeBorder(
            image_resized, top, bottom, left, right,
            cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        
        image_rgb = cv2.cvtColor(image_padded, cv2.COLOR_BGR2RGB)
        
        image_normalized = image_rgb.astype(np.float32) / 255.0
        
        image_chw = np.transpose(image_normalized, (2, 0, 1))
        
        image_batch = np.expand_dims(image_chw, axis=0)
        
        return image_batch, (original_w, original_h), scale, (left, top)
    
    def postprocess_output(
        self,
        output: np.ndarray,
        original_size: Tuple[int, int],
        scale: float,
        padding: Tuple[int, int],
        conf_threshold: float = None,
        iou_threshold: float = None
    ) -> List[dict]:
        """
        Postprocess Triton output to detection format (Segmentation model)
        """
        conf_threshold = conf_threshold or settings.confidence_threshold
        iou_threshold = iou_threshold or settings.iou_threshold
        
        original_w, original_h = original_size
        pad_left, pad_top = padding
        
        if output.shape[1] < output.shape[2]:
            output = np.transpose(output, (0, 2, 1))
            logger.debug(f"Transposed output shape: {output.shape}")
        
        predictions = output[0]
        
        boxes = predictions[:, :4]  
        confidences = predictions[:, 4]  
        
        logger.debug(f"Total predictions: {len(predictions)}, "
                    f"Confidence > {conf_threshold}: {(confidences > conf_threshold).sum()}")
        
        mask = confidences > conf_threshold
        boxes = boxes[mask]
        confidences = confidences[mask]
        
        if len(boxes) == 0:
            logger.info("No detections above confidence threshold")
            return []
        
        x_center = boxes[:, 0]
        y_center = boxes[:, 1]
        width = boxes[:, 2]
        height = boxes[:, 3]
        
        x_center = (x_center - pad_left) / scale
        y_center = (y_center - pad_top) / scale
        width = width / scale
        height = height / scale
        
        x_min = x_center - width / 2
        y_min = y_center - height / 2
        x_max = x_center + width / 2
        y_max = y_center + height / 2
        
        x_min = np.clip(x_min, 0, original_w)
        y_min = np.clip(y_min, 0, original_h)
        x_max = np.clip(x_max, 0, original_w)
        y_max = np.clip(y_max, 0, original_h)
        
        boxes_xyxy = np.column_stack([x_min, y_min, x_max, y_max])
        
        indices = cv2.dnn.NMSBoxes(
            boxes_xyxy.tolist(),
            confidences.tolist(),
            conf_threshold,
            iou_threshold
        )
        
        if len(indices) == 0:
            logger.info("No detections after NMS")
            return []
        
        if isinstance(indices, np.ndarray):
            indices = indices.flatten()
        
        detections = []
        for idx in indices:
            x1, y1, x2, y2 = boxes_xyxy[idx]
            confidence = float(confidences[idx])
            
            centroid_x = float((x1 + x2) / 2)
            centroid_y = float((y1 + y2) / 2)
            radius = float((x2 - x1 + y2 - y1) / 4)
            
            detection = {
                "bbox": {
                    "x_min": float(x1),
                    "y_min": float(y1),
                    "x_max": float(x2),
                    "y_max": float(y2)
                },
                "centroid": (centroid_x, centroid_y),
                "radius": radius,
                "confidence": confidence,
                "class_id": 0 
            }
            
            detections.append(detection)
        
        logger.info(f"Final detections after NMS: {len(detections)}")
        return detections
    
    def detect(self, image_path: Path) -> List[dict]:
        """
        Run detection via Triton Inference Server (HTTP or gRPC)
        
        Args:
            image_path: Path to image file
            
        Returns:
            List of detections (same format as YOLODetector)
        """
        if not self.check_and_refresh():
            raise RuntimeError("Triton client not available. Check server connection.")
        
        try:
            from tritonclient import utils as triton_utils
            
            preprocessed, original_size, scale, padding = self.preprocess_image(image_path)
            
            logger.debug(f"Preprocessing complete: input_shape={preprocessed.shape}, "
                        f"original_size={original_size}, scale={scale:.3f}, padding={padding}")
            
            if self.use_grpc:
                import tritonclient.grpc as grpcclient
                inputs = []
                inputs.append(
                    grpcclient.InferInput(
                        self.input_name,
                        preprocessed.shape,
                        triton_utils.np_to_triton_dtype(preprocessed.dtype)
                    )
                )
                inputs[0].set_data_from_numpy(preprocessed)
                
                outputs = []
                outputs.append(grpcclient.InferRequestedOutput(self.output_name))
            else:
                import tritonclient.http as httpclient
                inputs = []
                inputs.append(
                    httpclient.InferInput(
                        self.input_name,
                        preprocessed.shape,
                        triton_utils.np_to_triton_dtype(preprocessed.dtype)
                    )
                )
                inputs[0].set_data_from_numpy(preprocessed)
                
                outputs = []
                outputs.append(httpclient.InferRequestedOutput(self.output_name))
            
            response = self.client.infer(
                model_name=self.model_name,
                inputs=inputs,
                outputs=outputs
            )
            
            output = response.as_numpy(self.output_name)
            logger.debug(f"Inference complete: output_shape={output.shape}")
            
            detections = self.postprocess_output(
                output, 
                original_size, 
                scale, 
                padding
            )
            
            protocol_name = "gRPC" if self.use_grpc else "HTTP"
            logger.info(f"Triton ({protocol_name}) detected {len(detections)} objects in {image_path.name}")
            return detections
            
        except Exception as e:
            logger.error(f"Error during Triton inference: {e}", exc_info=True)
            if self.use_grpc and self.http_client and self.http_client.is_server_ready():
                logger.info("gRPC inference failed, trying HTTP fallback")
                self.use_grpc = False
                self.client = self.http_client
                return self.detect(image_path) 
            raise
    
    def check_and_refresh(self) -> bool:
        """Check if Triton server is available and refresh is_available status"""
        try:
            if not self.http_client:
                try:
                    import tritonclient.http as httpclient
                    self.http_client = httpclient.InferenceServerClient(
                        url=self.http_url,
                        verbose=False
                    )
                except Exception as e:
                    logger.debug(f"Failed to initialize HTTP client: {e}")
            
            if not self.grpc_client:
                try:
                    import tritonclient.grpc as grpcclient
                    self.grpc_client = grpcclient.InferenceServerClient(
                        url=self.grpc_url,
                        verbose=False
                    )
                except Exception as e:
                    logger.debug(f"Failed to initialize gRPC client: {e}")
            
            preferred_protocol = self.protocol.lower() == "grpc"
            
            if preferred_protocol and self.grpc_client:
                try:
                    if self.grpc_client.is_server_ready():
                        if self.grpc_client.is_model_ready(self.model_name):
                            self.is_available = True
                            self.client = self.grpc_client
                            self.use_grpc = True
                            logger.info(f"Triton available via gRPC at {self.grpc_url}, model: {self.model_name}")
                            return True
                        else:
                            logger.warning(f"Triton server ready but model '{self.model_name}' not ready")
                    else:
                        logger.debug(f"Triton gRPC server not ready at {self.grpc_url}")
                except Exception as e:
                    logger.warning(f"gRPC check failed at {self.grpc_url}: {e}")
            
            if self.http_client:
                try:
                    if self.http_client.is_server_ready():
                        if self.http_client.is_model_ready(self.model_name):
                            self.is_available = True
                            self.client = self.http_client
                            self.use_grpc = False
                            logger.info(f"Triton available via HTTP at {self.http_url}, model: {self.model_name}")
                            return True
                        else:
                            logger.warning(f"Triton server ready but model '{self.model_name}' not ready")
                    else:
                        logger.debug(f"Triton HTTP server not ready at {self.http_url}")
                except Exception as e:
                    logger.warning(f"HTTP check failed at {self.http_url}: {e}")
            
            self.is_available = False
            return False
        except Exception as e:
            logger.debug(f"Error checking Triton availability: {e}")
            self.is_available = False
            return False
    
    def health_check(self) -> bool:
        """Check if Triton server is healthy (dynamic check)"""
        return self.check_and_refresh()


triton_client = TritonClient()