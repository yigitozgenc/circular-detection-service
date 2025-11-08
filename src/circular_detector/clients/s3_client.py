"""
S3/MinIO Client - Low-level S3 operations using boto3
"""
import logging
from pathlib import Path
from typing import BinaryIO, Optional
from concurrent.futures import ThreadPoolExecutor
from src.circular_detector.models.storages import StorageMode
from src.circular_detector.config.settings import settings

logger = logging.getLogger(__name__)


class S3Client:
    """S3/MinIO Client for low-level S3 operations"""
    
    def __init__(self):
        self.mode = StorageMode.S3_ONLY
        self.s3_client = None
        self.bucket_name = settings.s3_bucket_name
        self.s3_prefix = settings.s3_prefix
        self.executor = ThreadPoolExecutor(max_workers=4)
        
        logger.info(f"S3Client initialized in {self.mode.upper()} mode")
        
        self._initialize_s3()
    
    def _initialize_s3(self):
        """Initialize S3 client"""
        try:
            import boto3
            from botocore.exceptions import ClientError
            
            if settings.s3_endpoint_url:
                self.s3_client = boto3.client(
                    's3',
                    endpoint_url=settings.s3_endpoint_url,
                    aws_access_key_id=settings.s3_access_key,
                    aws_secret_access_key=settings.s3_secret_key,
                    region_name=settings.s3_region,
                    use_ssl=False  
                )
            else:
                self.s3_client = boto3.client(
                    's3',
                    aws_access_key_id=settings.s3_access_key,
                    aws_secret_access_key=settings.s3_secret_key,
                    region_name=settings.s3_region
                )
            
            try:
                self.s3_client.head_bucket(Bucket=self.bucket_name)
                logger.info(f"MinIO/S3 bucket '{self.bucket_name}' is accessible")
            except ClientError as e:
                error_code = e.response['Error']['Code']
                if error_code == '404' or error_code == 'NoSuchBucket':
                    logger.info(f"Creating MinIO/S3 bucket: {self.bucket_name}")
                    try:
                        if settings.s3_endpoint_url:
                            self.s3_client.create_bucket(Bucket=self.bucket_name)
                        else:
                            self.s3_client.create_bucket(
                                Bucket=self.bucket_name,
                                CreateBucketConfiguration={'LocationConstraint': settings.s3_region}
                            )
                    except ClientError as create_error:
                        if create_error.response['Error']['Code'] != 'BucketAlreadyOwnedByYou':
                            raise
                    
                    if settings.s3_public_read:
                        self._set_public_read_policy()
                else:
                    raise
            
            logger.info("S3 client initialized successfully")
            
        except ImportError:
            logger.error("boto3 not installed. Run: uv add boto3")
            logger.warning("Falling back to LOCAL_ONLY mode")
            self.mode = StorageMode.LOCAL_ONLY
            self.s3_client = None
        except Exception as e:
            logger.error(f"Error initializing S3: {e}")
            logger.warning("Falling back to LOCAL_ONLY mode")
            self.mode = StorageMode.LOCAL_ONLY
            self.s3_client = None
    
    def _set_public_read_policy(self):
        """Set bucket policy for public read access"""
        try:
            import json
            
            policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Sid": "PublicReadGetObject",
                        "Effect": "Allow",
                        "Principal": "*",
                        "Action": "s3:GetObject",
                        "Resource": f"arn:aws:s3:::{self.bucket_name}/*"
                    }
                ]
            }
            
            self.s3_client.put_bucket_policy(
                Bucket=self.bucket_name,
                Policy=json.dumps(policy)
            )
            
            logger.info(f"Public read policy set for bucket: {self.bucket_name}")
            
        except Exception as e:
            logger.warning(f"Could not set public read policy: {e}")
    
    def _get_s3_key(self, filename: str, file_type: str = "images") -> str:
        """Generate S3 key for file"""
        return f"{self.s3_prefix}/{file_type}/{filename}"
    
    def upload_file_from_path(self, local_path: Path, s3_key: str) -> Optional[str]:
        """
        Upload file to S3 from local path
        """
        if not self.s3_client:
            logger.warning("S3 client not available")
            return None
        
        try:
            self.s3_client.upload_file(
                str(local_path),
                self.bucket_name,
                s3_key
            )
            
            s3_url = self.get_s3_url(s3_key)
            logger.info(f"Uploaded to S3: {s3_key}")
            return s3_url
            
        except Exception as e:
            logger.error(f"Error uploading to S3: {e}")
            return None
    
    def upload_file_from_obj(
        self,
        file: BinaryIO,
        s3_key: str,
        content_type: str = None,
        metadata: dict = None
    ) -> Optional[str]:
        """
        Upload file from BinaryIO to S3
        """
        if not self.s3_client:
            logger.warning("S3 client not available")
            return None
        
        try:
            extra_args = {}
            if content_type:
                extra_args['ContentType'] = content_type
            if metadata:
                extra_args['Metadata'] = {str(k): str(v) for k, v in metadata.items()}
            
            if extra_args:
                self.s3_client.upload_fileobj(
                    file,
                    self.bucket_name,
                    s3_key,
                    ExtraArgs=extra_args
                )
            else:
                self.s3_client.upload_fileobj(
                    file,
                    self.bucket_name,
                    s3_key
                )
            
            try:
                self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            except Exception as verify_error:
                logger.error(f"Upload verification failed: {verify_error}")
                raise Exception(f"Uploaded file not found in S3: {s3_key}")
            
            s3_url = self.get_s3_url(s3_key)
            logger.info(f"Uploaded file to S3: {s3_key} -> {s3_url}")
            return s3_url
            
        except Exception as e:
            logger.error(f"Error uploading file to S3 (bucket: {self.bucket_name}, key: {s3_key}): {e}")
            raise
    
    def upload_file_background(self, local_path: Path, s3_key: str):
        """
        Upload to S3 in background (non-blocking)
        """
        def _upload():
            try:
                self.upload_file_from_path(local_path, s3_key)
            except Exception as e:
                logger.error(f"Background S3 upload failed: {e}")
        
        self.executor.submit(_upload)
        logger.debug(f"Scheduled background upload: {s3_key}")
    
    def download_file(self, s3_key: str, local_path: Path) -> bool:
        """
        Download file from S3
        """
        if not self.s3_client:
            logger.warning("S3 client not available")
            return False
        
        try:
            local_path.parent.mkdir(parents=True, exist_ok=True)
            
            self.s3_client.download_file(
                self.bucket_name,
                s3_key,
                str(local_path)
            )
            
            logger.info(f"Downloaded from S3: {s3_key}")
            return True
            
        except Exception as e:
            logger.error(f"Error downloading from S3: {e}")
            return False
    
    def get_s3_url(self, s3_key: str) -> str:
        """Get public URL for S3 object"""
        if settings.s3_endpoint_url:
            return f"{settings.s3_endpoint_url}/{self.bucket_name}/{s3_key}"
        else:
            return f"https://{self.bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
    
    def file_exists(self, s3_key: str) -> bool:
        """Check if file exists in S3"""
        if not self.s3_client:
            return False
        
        try:
            self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            return True
        except:
            return False
    
    def delete_file(self, s3_key: str) -> bool:
        """Delete file from S3"""
        if not self.s3_client:
            return False
        
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=s3_key)
            logger.info(f"Deleted from S3: {s3_key}")
            return True
        except Exception as e:
            logger.error(f"Error deleting from S3: {e}")
            return False
    
    def get_mode(self) -> StorageMode:
        """Get current storage mode"""
        return self.mode
    
    def is_enabled(self) -> bool:
        """Check if S3 is enabled and working"""
        return self.s3_client is not None


s3_client = S3Client()

