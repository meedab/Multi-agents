import sys
import os

# Add the parent directory to sys.path to allow relative imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, HTTPException, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from models.schemas import PipelineRequest
from agents.pipeline_orchestrator import PipelineOrchestrator
from core.config import settings
from typing import Optional
import litellm

# Global LiteLLM Configuration
litellm.api_base = settings.LITELLM_API_BASE
litellm.api_key = settings.LITELLM_API_KEY
litellm.set_verbose = False

app = FastAPI(
    title="Agents Platform - Enterprise Document Intelligence",
    description="Standardized, Versioned, and Intelligent Multi-Agent Platform",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount individual agent routers
from agents.document_extractor.service import router as de_router
from agents.metadata_agent.service import router as meta_router
from agents.embedding_agent.service import router as emb_router
from agents.insight_agent.service import router as insight_router
from agents.universal_agents.service import router as universal_router

app.include_router(de_router, tags=["Agents"])
app.include_router(meta_router, tags=["Agents"])
app.include_router(emb_router, tags=["Agents"])
app.include_router(insight_router, tags=["Agents"])
app.include_router(universal_router)

@app.post("/pipeline/run", tags=["Pipeline"])
async def run_full_pipeline(
    file: UploadFile = File(...),
    company_id: Optional[str] = Form(None),
    fiscal_year: Optional[str] = Form(None),
    bucketname: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    correlation_id: Optional[str] = Form(None)
):
    """
    Universal Document Intelligence Pipeline (Binary File Input).
    
    This is the production-ready endpoint for processing ANY document type.
    Runs: Router -> Extractor (Intelligent) -> Chunking -> Metadata -> Embeddings
    
    Works with:
    - PDF, DOCX, XLSX, PPTX, Images
    - Any domain (not just financial)
    - Automatic intelligent metadata extraction
    - LLM-powered summaries and insights
    
    Returns complete analysis JSON with embeddings ready for vector storage.
    """
    from agents.pipeline_orchestrator_universal import UniversalPipelineOrchestrator
    
    result = await UniversalPipelineOrchestrator.run(
        file=file,
        bucketname=bucketname,
        token=token,
        company_id=company_id,
        fiscal_year=fiscal_year,
        correlation_id=correlation_id,
        store_embeddings=False  # Return embeddings in response
    )
    
    if result.get("status") == "failed":
        raise HTTPException(status_code=500, detail=result)
        
    return result

@app.post("/pipeline/enqueue", tags=["Pipeline"])
async def enqueue_pipeline_job(
    file: UploadFile = File(...),
    bucketname: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    company_id: Optional[str] = Form(None),
    fiscal_year: Optional[str] = Form(None),
    correlation_id: Optional[str] = Form(None)
):
    """
    Enqueues a pipeline job for asynchronous processing via BullMQ.
    Ideal for large documents that would timeout a standard HTTP request.
    """
    from utils.queue_factory import get_queue
    import shutil
    import uuid
    
    # 1. Save file to temporary storage for the worker
    os.makedirs(settings.TEMP_STORAGE_PATH, exist_ok=True)
    job_id = str(uuid.uuid4())
    temp_filename = f"job_{job_id}_{file.filename}"
    file_path = os.path.join(settings.TEMP_STORAGE_PATH, temp_filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # 2. Add to Queue
    q = get_queue("agents_pipeline")
    job = await q.add("process_document", {
        "file_path": file_path,
        "bucketname": bucketname,
        "token": token,
        "company_id": company_id,
        "fiscal_year": fiscal_year,
        "correlation_id": correlation_id or job_id,
        "cleanup": True
    })
    
    return {
        "status": "queued",
        "job_id": job.id,
        "correlation_id": correlation_id or job_id
    }

@app.get("/pipeline/status/{job_id}", tags=["Pipeline"])
async def get_pipeline_status(job_id: str):
    """
    Checks the status of an enqueued job and returns the output JSON if completed.
    This is the professional way to handle long-running async tasks.
    """
    from utils.queue_factory import get_queue
    from bullmq import Job
    q = get_queue("agents_pipeline")
    
    # Retrieve the job from BullMQ/Redis
    job = await Job.fromId(q, job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    state = await job.getState()
    
    if state == "completed":
        # The returnvalue already contains "status": "completed" and all requested fields
        # Returning it directly makes the async polling result identical to the sync result.
        if isinstance(job.returnvalue, dict):
            return job.returnvalue
        return {
            "job_id": job_id,
            "status": "completed",
            "progress": job.progress,
            "result": job.returnvalue
        }
    elif state == "failed":
        return {
            "job_id": job_id,
            "status": "failed",
            "error": job.failedReason or "Unknown error",
            "correlation_id": getattr(job, "data", {}).get("correlation_id", job_id)
        }
    else:
        return {
            "job_id": job_id,
            "status": state,
            "progress": job.progress,
            "correlation_id": getattr(job, "data", {}).get("correlation_id", job_id)
        }

@app.post("/pipeline/run-upload", tags=["Pipeline"])
async def run_intelligent_pipeline(
    file: UploadFile = File(...),
    bucketname: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    company_id: Optional[str] = Form(None),
    fiscal_year: Optional[str] = Form(None),
    correlation_id: Optional[str] = Form(None)
):
    """
    Enhanced Intelligent Pipeline (Binary File Upload).
    
    Features:
    - Accepts binary file upload (multipart/form-data)
    - Intelligent metadata generation (LLM-powered)
    - Smart chunking with context preservation
    - Automatic embedding and vector storage
    - Image upload to external bucket (optional)
    
    Returns comprehensive analysis including:
    - Document extraction results
    - Intelligent metadata (topics, entities, sentiment)
    - LLM-generated summary
    - Chunking statistics
    - Embedding storage results
    """
    from agents.pipeline_orchestrator_v2 import PipelineOrchestratorV2
    
    result = await PipelineOrchestratorV2.run_from_upload(
        file=file,
        bucketname=bucketname,
        token=token,
        company_id=company_id,
        fiscal_year=fiscal_year,
        correlation_id=correlation_id
    )
    
    if result.get("status") == "failed":
        raise HTTPException(status_code=500, detail=result)
        
    return result

@app.get("/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "platform": "Agents Platform",
        "version": "2.0.0",
        "capabilities": ["multi-format", "intelligent-routing", "quality-gates"]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
