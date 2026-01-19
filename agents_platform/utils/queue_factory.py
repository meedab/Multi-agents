import redis.asyncio as redis
from bullmq import Queue
from core.config import settings

# Async Redis Connection
redis_connection = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    password=settings.REDIS_PASSWORD,
    db=settings.REDIS_DB,
    decode_responses=True
)

def get_queue(name: str) -> Queue:
    """Returns a BullMQ queue by name."""
    return Queue(name, {"connection": redis_connection})
