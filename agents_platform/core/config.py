from pydantic_settings import BaseSettings
from typing import Optional
import os

class Settings(BaseSettings):
    # System
    TEMP_STORAGE_PATH: str = "temp_uploads_agents"
    MAX_UPLOAD_SIZE: int = 200 * 1024 * 1024  # 200 MB
    
    # External Integration
    # URL Format can contain {bucket} placeholder
    UPLOAD_API_URL: str = "https://api.tybotflow.com/api/v1/domains/{bucket}/upload"
    UPLOAD_API_TIMEOUT: int = 30
    UPLOAD_RETRIES: int = 3
    
    # AI / LLM
    LITELLM_API_KEY: Optional[str] = None
    LITELLM_MODEL: str = "openai/gpt-4o-mini"
    LITELLM_EMBEDDING_MODEL: str = "openai/text-embedding-3-small"
    LITELLM_API_BASE: Optional[str] = "https://toknroutertybot.tybotflow.com/"
    
    # Chunking
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 150

    # OCR
    TESSERACT_PATH: Optional[str] = None

    # Redis / BullMQ
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: Optional[str] = None
    REDIS_DB: int = 0

    class Config:
        env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
        extra = "ignore"

settings = Settings()
