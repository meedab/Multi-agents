
import redis.asyncio as redis
from bullmq import Queue, Worker, Job
from config import settings
import logging

# Async Redis Connection
redis_connection = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    password=settings.REDIS_PASSWORD,
    db=settings.REDIS_DB,
    decode_responses=True
)

INGESTION_QUEUE_NAME = "financial_rag_ingestion"

def get_ingestion_queue() -> Queue:
    """Returns the main ingestion queue."""
    # BullMQ Python requires a connection dict or object
    return Queue(INGESTION_QUEUE_NAME, {"connection": redis_connection})

# We'll need a way for workers to reference specific queues if we split queues or use one with job names
# For strictly sequential flow mandated by prompt, we can use distinct queues or event-based flow.
# The architectural diagram I designed uses distinct queues for clarity: 
# Q_Extract, Q_OCR, etc. 

QUEUES = {
    "extract": "q_extract_document",
    "ocr": "q_process_images",
    "chunk": "q_chunk_document",
    "metadata": "q_generate_metadata",
    "embedding": "q_generate_embeddings",
    "persist": "q_persist_assets",
    "insight": "q_generate_insights",
    "finalize": "q_finalize_document"
}

def get_queue(name: str) -> Queue:
    if name not in QUEUES:
        raise ValueError(f"Unknown queue alias: {name}")
    return Queue(QUEUES[name], {"connection": redis_connection})
