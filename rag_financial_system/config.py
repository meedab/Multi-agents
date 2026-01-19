
import os
from typing import Optional
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # API Keys
    OPENAI_API_KEY: Optional[str] = None
    LITELLM_API_KEY: Optional[str] = None
    LITELLM_API_BASE: Optional[str] = None
    
    # Supabase
    SUPABASE_URL: str
    SUPABASE_SERVICE_KEY: str
    SUPABASE_STORAGE_BUCKET: str = "financial-documents"
    
    # Models
    LITELLM_MODEL: str = "gpt-4.1-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS: int = 1536
    
    # Processing
    TEXT_CHUNK_SIZE: int = 1000
    TEXT_CHUNK_OVERLAP: int = 150
    OCR_CHUNK_SIZE: int = 600
    OCR_CHUNK_OVERLAP: int = 150
    RETRIEVAL_TOP_K: int = 5
    AGENTS_PLATFORM_URL: str = "http://localhost:8000"
    
    # Redis / BullMQ
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = None
    
    # Paths
    BASE_DIR: str = os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')
    LOCAL_IMAGE_DIR: str = os.path.join(BASE_DIR, "extracted_images").replace('\\', '/')
    TESSERACT_PATH: Optional[str] = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    TESSDATA_DIR: Optional[str] = os.path.join(BASE_DIR, "tessdata").replace('\\', '/')

    class Config:
        env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
        case_sensitive = True
        extra = "ignore"

settings = Settings()

# Ensure directories exist
os.makedirs(settings.LOCAL_IMAGE_DIR, exist_ok=True)
if settings.TESSDATA_DIR:
    os.makedirs(settings.TESSDATA_DIR, exist_ok=True)
