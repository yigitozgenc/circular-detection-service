from enum import Enum


class StorageMode(str, Enum):
    """Storage operation modes"""
    LOCAL_ONLY = "local"
    S3_ONLY = "s3"
    HYBRID = "hybrid"