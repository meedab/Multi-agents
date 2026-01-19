import asyncio
import logging
import sys
import os

# Add parent directory to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bullmq import Worker, Job
from utils.queue_factory import redis_connection
from agents.pipeline_orchestrator_universal import UniversalPipelineOrchestrator
from fastapi import UploadFile
from io import BytesIO
import os

from core.config import settings
import litellm

# Global LiteLLM Configuration
litellm.api_base = settings.LITELLM_API_BASE
litellm.api_key = settings.LITELLM_API_KEY
litellm.set_verbose = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("AgentsWorker")

async def process_pipeline_job(job: Job, token: str):
    """
    Process a document intelligence pipeline job asynchronously.
    Returns the same format as the /pipeline/run endpoint.
    """
    logger.info(f"--- STARTING JOB {job.id} ---")
    data = job.data
    
    file_path = data.get("file_path")
    if not file_path or not os.path.exists(file_path):
        logger.error(f"Job {job.id} failed: File {file_path} not found")
        return {"status": "failed", "error": f"File {file_path} not found"}
        
    logger.info(f"Job {job.id}: Loading file {os.path.basename(file_path)}")
    
    # Create mock UploadFile
    with open(file_path, "rb") as f:
        content = f.read()
        
    mock_file = UploadFile(
        filename=os.path.basename(file_path),
        file=BytesIO(content)
    )
    
    try:
        logger.info(f"Job {job.id}: Starting UniversalPipelineOrchestrator...")
        
        # Use the same orchestrator as /pipeline/run for consistent output
        result = await UniversalPipelineOrchestrator.run(
            file=mock_file,
            bucketname=data.get("bucketname"),
            token=data.get("token"),
            chunk_size=data.get("chunk_size"),
            chunk_overlap=data.get("chunk_overlap"),
            max_chunks=data.get("max_chunks") or 500,
            return_embeddings=data.get("return_embeddings", True),
            skip_images=data.get("skip_images", False),
            company_id=data.get("company_id"),
            fiscal_year=data.get("fiscal_year"),
            correlation_id=data.get("correlation_id") or job.id,
            store_embeddings=data.get("store_embeddings", False)
        )
        
        logger.info(f"--- JOB {job.id} COMPLETED SUCCESSFULLY ---")
        return result
        
    except Exception as e:
        logger.error(f"--- JOB {job.id} FAILED: {str(e)} ---", exc_info=True)
        return {
            "status": "failed", 
            "error": str(e),
            "correlation_id": data.get("correlation_id") or job.id
        }
    finally:
        # Optionally cleanup temp file
        if data.get("cleanup") and os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"Job {job.id}: Cleaned up temp file")
            except Exception as e:
                logger.warning(f"Job {job.id}: Failed to cleanup temp file: {e}")

async def main():
    worker = Worker("agents_pipeline", process_pipeline_job, {"connection": redis_connection})
    logger.info("Agents Worker started and waiting for jobs...")
    try:
        while True:
            await asyncio.sleep(3600)
    except asyncio.CancelledError:
        await worker.close()

if __name__ == "__main__":
    asyncio.run(main())
