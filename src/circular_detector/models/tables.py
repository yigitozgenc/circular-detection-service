from sqlalchemy import Column, String, Integer, Float, DateTime, Enum
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
from src.circular_detector.models.schemas import ImageStatus

Base = declarative_base()

class ImageRecord(Base):
    """Image metadata table"""
    __tablename__ = "images"
    
    id = Column(String, primary_key=True)
    filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_size = Column(Integer, nullable=False)
    width = Column(Integer)
    height = Column(Integer)
    format = Column(String)
    status = Column(Enum(ImageStatus), default=ImageStatus.UPLOADED)
    object_count = Column(Integer, default=0)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)


class CircularObjectRecord(Base):
    """Circular object table"""
    __tablename__ = "circular_objects"
    
    id = Column(String, primary_key=True)
    image_id = Column(String, nullable=False, index=True)
    bbox_x_min = Column(Float, nullable=False)
    bbox_y_min = Column(Float, nullable=False)
    bbox_x_max = Column(Float, nullable=False)
    bbox_y_max = Column(Float, nullable=False)
    centroid_x = Column(Float, nullable=False)
    centroid_y = Column(Float, nullable=False)
    radius = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
