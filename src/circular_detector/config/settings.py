"""
Configuration settings for the application
"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Literal, Optional
from pathlib import Path
import os


class Settings(BaseSettings):
    """Application settings"""
    
    # Environment
    environment: Literal["development", "staging", "production"] = "development"
    
    # Service
    service_name: str = "circular-detector"
    api_version: str = "v1"
    
    # Storage
    storage_path: Path = Field(default=Path("storage"))
    max_upload_size: int = Field(default=10 * 1024 * 1024)  # 10MB
    allowed_extensions: set = {"jpg", "jpeg", "png", "bmp"}
    
    # S3 Storage Configuration
    use_s3: bool = Field(default=True)  # Use S3 for artifacts
    s3_bucket_name: str = Field(default="circular-detector-artifacts")
    s3_region: str = Field(default="us-east-1")
    s3_endpoint_url: Optional[str] = Field(
        default_factory=lambda: (
            os.getenv("MINIO_ENDPOINT") or
            os.getenv("S3_ENDPOINT_URL") or
            ("http://minio:9000" if os.path.exists('/.dockerenv') else "http://localhost:9000")
        )
    )  
    s3_access_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("MINIO_ROOT_USER") or os.getenv("S3_ACCESS_KEY") or "minioadmin"
    )  
    s3_secret_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("MINIO_ROOT_PASSWORD") or os.getenv("S3_SECRET_KEY") or "minioadmin"
    )  
    s3_prefix: str = Field(default="artifacts")  # Prefix for all S3 keys
    s3_public_read: bool = Field(default=True)  
    
    postgres_user: str = Field(default="circular_detector")
    postgres_password: str = Field(default="circular_detector_pass")
    postgres_db: str = Field(default="circular_detector_db")
    postgres_host: str = Field(
        default_factory=lambda: os.getenv("POSTGRES_HOST") or ("postgres" if os.path.exists('/.dockerenv') else "localhost")
    )  
    postgres_port: int = Field(default=5432)
    
    @property
    def db_url(self) -> str:
        """Construct PostgreSQL connection URL from components"""
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
    # Model Detection Thresholds
    confidence_threshold: float = 0.5
    iou_threshold: float = 0.45
    
    # Triton Inference Server Configuration
    triton_url: str = "localhost:8001"        
    triton_grpc_url: str = "localhost:8002"   
    triton_model_name: str = "detector"
    triton_protocol: Literal["http", "grpc"] = Field(default="grpc")
    
    # Logging
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()


# Ensure storage directory exists
settings.storage_path.mkdir(parents=True, exist_ok=True)