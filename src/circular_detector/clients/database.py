from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from src.circular_detector.config.settings import Settings
from src.circular_detector.models.tables import Base, ImageRecord, CircularObjectRecord
from src.circular_detector.models.schemas import ImageStatus
import logging
from datetime import datetime
from typing import List, Optional

logger = logging.getLogger(__name__)

class DatabaseClient:
    def __init__(self, db_url: str = None):
        self.db_url = db_url or Settings().db_url
        
        # Connection pool settings for PostgreSQL (production-ready)
        pool_kwargs = {
            "pool_size": 10,              
            "max_overflow": 20,           
            "pool_pre_ping": True,        
            "pool_recycle": 3600,         
            "echo": False
        }
        
        self.engine = create_engine(self.db_url, **pool_kwargs)
        self.SessionLocal = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)
        db_info = self.db_url.split('@')[-1] if '@' in self.db_url else self.db_url
        logger.info(f"PostgreSQL database initialized: {db_info}")

    
    def get_session(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    def create_image_record(
        self,
        image_id: str,
        filename: str,
        file_path: str,
        file_size: int,
        width: int,
        height: int,
        format: str
    ) -> ImageRecord:
        """Create image metadata record"""
        session = self.get_session()
        try:
            record = ImageRecord(
                id=image_id,
                filename=filename,
                file_path=file_path,
                file_size=file_size,
                width=width,
                height=height,
                format=format
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            logger.info(f"Image record created: {image_id}")
            return record
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating image record: {e}")
            raise
        finally:
            session.close()
    
    def get_image_record(self, image_id: str) -> Optional[ImageRecord]:
        """Get image record by ID"""
        session = self.get_session()
        try:
            return session.query(ImageRecord).filter(ImageRecord.id == image_id).first()
        finally:
            session.close()
    
    def update_image_status(
        self,
        image_id: str,
        status: ImageStatus,
        object_count: int = None
    ):
        """Update image processing status"""
        session = self.get_session()
        try:
            record = session.query(ImageRecord).filter(ImageRecord.id == image_id).first()
            if record:
                record.status = status
                if object_count is not None:
                    record.object_count = object_count
                if status == ImageStatus.COMPLETED:
                    record.processed_at = datetime.utcnow()
                session.commit()
                logger.info(f"Image status updated: {image_id} -> {status}")
        except Exception as e:
            session.rollback()
            logger.error(f"Error updating image status: {e}")
            raise
        finally:
            session.close()
    
    def create_circular_object(
        self,
        object_id: str,
        image_id: str,
        bbox: dict,
        centroid: tuple,
        radius: float,
        confidence: float
    ) -> CircularObjectRecord:
        """Create circular object record"""
        session = self.get_session()
        try:
            record = CircularObjectRecord(
                id=object_id,
                image_id=image_id,
                bbox_x_min=bbox["x_min"],
                bbox_y_min=bbox["y_min"],
                bbox_x_max=bbox["x_max"],
                bbox_y_max=bbox["y_max"],
                centroid_x=centroid[0],
                centroid_y=centroid[1],
                radius=radius,
                confidence=confidence
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            logger.info(f"Circular object created: {object_id}")
            return record
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating circular object: {e}")
            raise
        finally:
            session.close()
    
    def get_objects_by_image(self, image_id: str) -> List[CircularObjectRecord]:
        """Get all circular objects for an image"""
        session = self.get_session()
        try:
            return session.query(CircularObjectRecord).filter(
                CircularObjectRecord.image_id == image_id
            ).all()
        finally:
            session.close()
    
    def get_object_by_id(self, object_id: str) -> Optional[CircularObjectRecord]:
        """Get circular object by ID"""
        session = self.get_session()
        try:
            return session.query(CircularObjectRecord).filter(
                CircularObjectRecord.id == object_id
            ).first()
        finally:
            session.close()


db_client = DatabaseClient()