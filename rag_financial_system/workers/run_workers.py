import asyncio
import logging
import sys
import os

# Path fixes
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir) # rag_financial_system
root_dir = os.path.dirname(parent_dir)   # pipeligne-insert-doc-rag

if parent_dir not in sys.path:
    sys.path.append(parent_dir)
if root_dir not in sys.path:
    sys.path.append(root_dir)
    
# Optional: Add agents_platform specifically if needed, but adding root usually suffices for "import agents_platform"
agents_platform_dir = os.path.join(root_dir, "agents_platform")
if agents_platform_dir not in sys.path:
    sys.path.append(agents_platform_dir)
    
sys.path.append(current_dir)
from bullmq import Worker
from workers.definitions import (
    extract_document_worker,
    process_images_worker,
    chunk_document_worker,
    generate_metadata_worker,
    generate_embeddings_worker,
    persist_assets_worker,
    generate_insights_worker,
    finalize_document_worker
)
from queue_factory import redis_connection, QUEUES

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("WorkerRunner")

async def main():
    print("DEBUG: Initializing Workers...", flush=True)
    logger.info("Initializing Workers...")
    
    # Define workers for each queue
    # Note: In production, these might be distributed across different containers
    
    workers = [
        Worker(QUEUES["extract"], extract_document_worker, {"connection": redis_connection}),
        Worker(QUEUES["ocr"], process_images_worker, {"connection": redis_connection}),
        Worker(QUEUES["chunk"], chunk_document_worker, {"connection": redis_connection}),
        Worker(QUEUES["metadata"], generate_metadata_worker, {"connection": redis_connection}),
        Worker(QUEUES["embedding"], generate_embeddings_worker, {"connection": redis_connection}),
        Worker(QUEUES["persist"], persist_assets_worker, {"connection": redis_connection}),
        Worker(QUEUES["insight"], generate_insights_worker, {"connection": redis_connection}),
        Worker(QUEUES["finalize"], finalize_document_worker, {"connection": redis_connection})
    ]

    # Try to add Agents Platform Worker if available
    try:
        from agents_platform.workers.agent_worker import process_pipeline_job
        logger.info("Adding Agents Platform Worker (agents_pipeline)")
        workers.append(
            Worker("agents_pipeline", process_pipeline_job, {"connection": redis_connection})
        )
    except ImportError as e:
        logger.warning(f"Could not import Agents Platform Worker: {e}")
    except Exception as e:
        logger.warning(f"Error adding Agents Platform Worker: {e}")
    
    logger.info(f"Started {len(workers)} workers. Waiting for jobs...")
    
    # Keep running
    stop_event = asyncio.Event()

    def signal_handler():
        logger.info("Signal received, shutting down...")
        stop_event.set()

    # Register signal handlers for graceful shutdown (unavailable on Windows for SIGTERM/SIGINT in some loops, but we can try)
    import signal
    if sys.platform != "win32":
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGINT, signal_handler)
        loop.add_signal_handler(signal.SIGTERM, signal_handler)
    
    # On Windows, we need to poll or use a different approach for cancellation if run in IDE
    # But for now, let's keep the sleep loop but check the event
    
    try:
        # If on Windows and signal handlers are tricky with asyncio, we can stick to sleep loop but wrapped in try-except
        while not stop_event.is_set():
             await asyncio.sleep(1)
            
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Shutting down workers...")
    finally:
        logger.info("Closing workers...")
        for w in workers:
            await w.close()

if __name__ == "__main__":
    asyncio.run(main())
