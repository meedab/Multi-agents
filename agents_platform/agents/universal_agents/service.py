from fastapi import APIRouter, HTTPException, Body, UploadFile, File, Form
from typing import List, Dict, Any, Optional
import uuid
import logging
from agents.universal_agents.chunking_agent import UniversalChunker
from agents.universal_agents.metadata_agent import UniversalMetadataAgent
from agents.universal_agents.embedding_agent import UniversalEmbeddingAgent
from agents.document_extractor.service import agent_v2 as extractor_agent
from models.schemas import ExtendedAgentResponse

router = APIRouter(prefix="/agents/universal", tags=["Universal Agents"])
logger = logging.getLogger("UniversalAgentsService")

@router.post("/extract")
async def universal_extract(
    file: UploadFile = File(...),
    bucketname: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    correlation_id: Optional[str] = Form(None)
):
    """Step 1: Universal Extraction (Input: Binary File)"""
    cid = correlation_id or str(uuid.uuid4())
    try:
        result = await extractor_agent.process(
            file=file,
            bucketname=bucketname,
            token=token,
            lite_llm_api_key=None,
            lite_llm_model=None,
            correlation_id=cid
        )
        return result
    except Exception as e:
        logger.error(f"[{cid}] Extraction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/chunk")
async def universal_chunk(
    body: Dict[str, Any]
):
    """Step 2: Universal Chunking (Input: Output from Step 1)"""
    try:
        # Flexible input handling: 
        # 1. Wrapped in "extraction_output"
        # 2. Direct Agent 1 output (has "document" key)
        # 3. Direct document data
        
        if "extraction_output" in body:
            doc_data = body["extraction_output"].get("document") or body["extraction_output"]
        elif "document" in body:
            doc_data = body["document"]
        else:
            doc_data = body

        # Prepare input for chunker
        chunking_input = {
            "pages": doc_data.get("pages", []),
            "global_metadata": doc_data.get("global_metadata", {}),
            "document_info": {
                "file_name": doc_data.get("file_name"),
                "document_id": doc_data.get("document_id"),
                "detected_category": doc_data.get("detected_category")
            }
        }
        
        # Determine parameters
        c_size = body.get("chunk_size")
        c_overlap = body.get("chunk_overlap")
        
        chunker = UniversalChunker(chunk_size=c_size, chunk_overlap=c_overlap)
        chunks = chunker.run(chunking_input)
        
        return {
            "chunks": chunks, 
            "global_metadata": chunking_input["global_metadata"], # Preserve for next step
            "document_info": chunking_input["document_info"],
            "chunking_params": {
                "size": chunker.chunk_size,
                "overlap": chunker.chunk_overlap
            }
        }
    except Exception as e:
        logger.error(f"Chunking failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/metadata")
async def universal_metadata(
    body: Dict[str, Any] = Body(...)
):
    """Step 3: Intelligent Metadata per Chunk (Input: Output from Step 2)"""
    try:
        # Flexible: check for 'chunks' key or use body directly if it's a list
        chunks = body.get("chunks") if isinstance(body, dict) else body
        global_meta = body.get("global_metadata") if isinstance(body, dict) else None
        
        if not chunks:
             raise HTTPException(status_code=400, detail="No chunks found in input")
             
        agent = UniversalMetadataAgent()
        enriched_chunks = agent.run(chunks, global_metadata=global_meta)
        
        return {
            "enriched_chunks": enriched_chunks, 
            "global_metadata": global_meta,
            "document_info": body.get("document_info") if isinstance(body, dict) else None
        }
    except Exception as e:
        logger.error(f"Metadata generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/embed")
async def universal_embed(
    body: Dict[str, Any] = Body(...)
):
    """Step 4: Universal Embedding (Input: Output from Step 3)"""
    try:
        # Flexible: check for 'enriched_chunks' key or use body directly
        chunks = body.get("enriched_chunks") if isinstance(body, dict) else body
        if not chunks:
             raise HTTPException(status_code=400, detail="No enriched chunks found in input")
             
        agent = UniversalEmbeddingAgent()
        result = agent.run(chunks, return_vectors=True)
        
        # Preserve context in final output
        if isinstance(body, dict):
            result["global_metadata"] = body.get("global_metadata")
            result["document_info"] = body.get("document_info")
        
        return result
    except Exception as e:
        logger.error(f"Embedding failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/pipeline/enqueue")
async def universal_pipeline_enqueue(
    file: UploadFile = File(...),
    bucketname: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    chunk_size: Optional[int] = Form(None),
    chunk_overlap: Optional[int] = Form(None),
    max_chunks: Optional[int] = Form(500),
    return_embeddings: Optional[bool] = Form(True),
    skip_images: Optional[bool] = Form(False),
    correlation_id: Optional[str] = Form(None)
):
    """Enqueue Universal Pipeline for Async Processing (BullMQ)"""
    from utils.queue_factory import get_queue
    from core.config import settings
    import shutil
    import os
    
    cid = correlation_id or str(uuid.uuid4())
    os.makedirs(settings.TEMP_STORAGE_PATH, exist_ok=True)
    
    file_path = os.path.join(settings.TEMP_STORAGE_PATH, f"univ_{cid}_{file.filename}")
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    q = get_queue("agents_pipeline")
    job = await q.add("process_universal", {
        "file_path": file_path,
        "bucketname": bucketname,
        "token": token,
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "max_chunks": max_chunks,
        "return_embeddings": return_embeddings,
        "skip_images": skip_images,
        "correlation_id": cid,
        "cleanup": True
    })
    
    return {
        "status": "queued",
        "job_id": job.id,
        "correlation_id": cid
    }

@router.get("/pipeline/status/{job_id}")
async def universal_pipeline_status(job_id: str):
    """Check status of a Universal Pipeline job"""
    from utils.queue_factory import get_queue
    from bullmq import Job
    
    q = get_queue("agents_pipeline")
    job = await Job.fromId(q, job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
        
    state = await job.getState()
    return {
        "job_id": job_id,
        "status": state,
        "result": job.returnvalue if state == "completed" else None,
        "error": job.failedReason if state == "failed" else None
    }

@router.post("/pipeline")
async def universal_pipeline(
    file: UploadFile = File(...),
    bucketname: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    chunk_size: Optional[int] = Form(None),
    chunk_overlap: Optional[int] = Form(None),
    max_chunks: Optional[int] = Form(500),
    return_embeddings: Optional[bool] = Form(True),
    skip_images: bool = Form(False),
    correlation_id: Optional[str] = Form(None)
):
    """Full Pipeline: Synchronous Execution (Extract -> Chunk -> Metadata -> Embed)"""
    from agents.pipeline_orchestrator_universal import UniversalPipelineOrchestrator
    
    cid = correlation_id or str(uuid.uuid4())
    logger.info(f"[{cid}] Running Refined Universal Pipeline")
    
    try:
        result = await UniversalPipelineOrchestrator.run(
            file=file,
            bucketname=bucketname,
            token=token,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            max_chunks=max_chunks,
            return_embeddings=return_embeddings,
            skip_images=skip_images,
            correlation_id=cid,
            store_embeddings=False
        )
        return result
    except Exception as e:
        logger.error(f"[{cid}] Pipeline failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
