from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
import sys
import os

# Path fixes
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.append(parent_dir)
sys.path.append(os.path.join(parent_dir, "agents_platform"))
sys.path.append(current_dir)
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os
import json
import logging
import shutil
from typing import Optional, List, Dict, Any
from config import settings
from supabase import create_client
from rag.qa_pipeline import QAPipeline
from queue_factory import get_queue, get_ingestion_queue

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

app = FastAPI(
    title="Financial RAG System",
    description="""
    Advanced Financial Retrieval-Augmented Generation System.
    
    ### Core Components:
    * **Ingestion Pipeline**: BullMQ-driven asynchronous processing (Agents 1-3).
    * **QA Strategy**: Hybrid search (pgvector) + Analyst Synthesis (Agent 4).
    * **Isolation**: Strict document separation by `document_id`.
    """,
    version="2.0.0",
    contact={
        "name": "Antigravity AI",
        "email": "support@antigravity.ai",
    },
    license_info={
        "name": "Proprietary",
    },
)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
WEB_DIR = os.path.join(os.path.dirname(__file__), "web")
if os.path.exists(WEB_DIR):
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

# Initialize QA pipeline
qa_pipeline = QAPipeline()

class QuestionRequest(BaseModel):
    question: str
    company_name: Optional[str] = None
    fiscal_year: Optional[str] = None
    document_id: Optional[int] = None
    history: Optional[List[Dict[str, str]]] = None

@app.get("/", response_class=HTMLResponse, tags=["UI"], summary="Web Interface")
async def read_root():
    """
    Serves the main web dashboard.
    """
    try:
        index_path = os.path.join(WEB_DIR, "index.html")
        if os.path.exists(index_path):
            with open(index_path, "r", encoding="utf-8") as f:
                return HTMLResponse(content=f.read())
        return HTMLResponse(content="<h1>Financial RAG System API</h1>")
    except Exception:
        return HTMLResponse(content="<h1>System Error</h1>", status_code=500)

@app.get("/health", tags=["System"], summary="Health Check")
async def health_check():
    """
    Basic health check to ensure the API is responsive.
    """
    return {"status": "healthy", "service": "Financial RAG System (+BullMQ)"}

@app.post("/pipeline/ingest", tags=["Ingestion"], summary="Unified Intelligent Ingestion")
async def pipeline_ingest(
    file: UploadFile = File(...),
    company_name: Optional[str] = Form(None),
    fiscal_year: Optional[str] = Form(None),
    correlation_id: Optional[str] = Form(None)
):
    """
    Unified entry point for the Financial RAG Pipeline.
    
    - Accepts ANY document format (PDF, Word, Excel, PPT, etc.)
    - Enqueues into BullMQ for asynchronous processing
    - Uses the Advanced Extraction Engine (AgentV2)
    - Generates Intelligent Metadata and Summaries
    """
    try:
        # 1. Save File Locally
        INGEST_DIR = os.path.join(settings.BASE_DIR, "temp_uploads_ingest")
        os.makedirs(INGEST_DIR, exist_ok=True)
        import uuid
        job_uuid = str(uuid.uuid4())
        file_path = os.path.join(INGEST_DIR, f"{job_uuid}_{file.filename}")
        
        with open(file_path, "wb") as f:
            f.write(await file.read())
            
        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)

        # 2. Register in Catalog
        catalog_resp = supabase.table("documents_catalog").insert({
            "filename": file.filename,
            "company_name": company_name or "Unknown",
            "fiscal_year": fiscal_year or "Unknown",
            "status": "queued",
            "progress": 0
        }).execute()

        if not catalog_resp.data:
            raise HTTPException(status_code=500, detail="Failed to register document.")

        doc_id = catalog_resp.data[0]["id"]
        
        # 3. Enqueue to BullMQ
        q = get_queue("extract")
        job = await q.add("extract_document", {
            "document_id": doc_id,
            "pdf_path": file_path,
            "company_name": company_name or "Unknown",
            "fiscal_year": fiscal_year or "Unknown",
            "correlation_id": correlation_id or job_uuid
        })
        
        return JSONResponse(content={
            "status": "queued",
            "document_id": doc_id, 
            "job_id": job.id,
            "correlation_id": correlation_id or job_uuid
        })
        
    except Exception as e:
        logging.error(f"Ingest setup failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload", tags=["Ingestion"], summary="Start Ingestion Pipeline")
async def upload_document(
    file: UploadFile = File(..., description="The PDF financial report"),
    company_name: str = Form(..., description="e.g. SONASID, TGCC"),
    fiscal_year: str = Form(..., description="e.g. 2024")
):
    """
    Endpoint starting the BullMQ-driven ingestion pipeline.
    """
    try:
        # 1. Save File Locally (Temporary for extraction worker)
        # In prod, upload to Supabase Storage first.
        # Here we save to a specific ingest dir.
        INGEST_DIR = os.path.join(settings.BASE_DIR, "temp_uploads_ingest")
        os.makedirs(INGEST_DIR, exist_ok=True)
        file_path = os.path.join(INGEST_DIR, file.filename)
        
        with open(file_path, "wb") as f:
            f.write(await file.read())
            
        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)

        # 2. Check Exists
        try:
            existing = supabase.table("documents_catalog").select("id").eq("company_name", company_name).eq("fiscal_year", fiscal_year).eq("filename", file.filename).single().execute()
            if existing and existing.data:
                doc_id = existing.data["id"]
                return JSONResponse(content={"status": "exists", "document_id": doc_id, "message": "Document already registered"})
        except Exception:
            pass

        # 3. Register in Catalog
        catalog_resp = supabase.table("documents_catalog").insert({
            "filename": file.filename,
            "company_name": company_name,
            "fiscal_year": fiscal_year,
            "status": "queued",
            "progress": 0
        }).execute()

        if not catalog_resp.data:
            raise HTTPException(status_code=500, detail="Failed to register document.")

        doc_id = catalog_resp.data[0]["id"]
        
        # 4. Enqueue Job to BullMQ (Extract Queue)
        # We push to the first queue in the chain.
        q = get_queue("extract")
        job = await q.add("extract_document", {
            "document_id": doc_id,
            "pdf_path": file_path,
            "company_name": company_name,
            "fiscal_year": fiscal_year
        }, opts={
            "attempts": 3,
            "backoff": {
                "type": "exponential",
                "delay": 2000
            }
        })
        
        logging.info(f"Enqueued job {job.id} for doc {doc_id}")

        return JSONResponse(content={
            "status": "queued",
            "document_id": doc_id, 
            "job_id": job.id,
            "message": "Ingestion queued successfully."
        })
        
    except Exception as e:
        logging.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/upload/status/{doc_id}", tags=["Ingestion"], summary="Poll Ingestion Progress")
async def get_upload_status(doc_id: int):
    """Poll progress for a document."""
    supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    resp = supabase.table("documents_catalog").select("progress", "status").eq("id", doc_id).single().execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Document not found")
    return JSONResponse(content=resp.data)

@app.post("/ask", tags=["Query"], summary="Ask Financial Question")
async def ask_question(request: QuestionRequest):
    try:
        if not request.question or len(request.question.strip()) == 0:
            raise HTTPException(status_code=400, detail="Question cannot be empty")
        
        # Build filter
        filter_metadata = {}
        if request.document_id:
            filter_metadata["document_id"] = request.document_id
        if request.company_name:
            filter_metadata["company_name"] = request.company_name
        if request.fiscal_year:
            filter_metadata["fiscal_year"] = request.fiscal_year

        # Resolve document_id early and check status
        if (request.company_name and request.fiscal_year) or request.document_id:
             supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
             try:
                 query = supabase.table("documents_catalog").select("id", "status")
                 if request.document_id:
                     query = query.eq("id", request.document_id)
                 else:
                     query = query.ilike("company_name", request.company_name).eq("fiscal_year", request.fiscal_year).limit(1)
                 
                 res = query.execute()
                 if res.data:
                     doc = res.data[0]
                     if doc["status"] != "ingested":
                         return JSONResponse(content={
                             "answer": "This document is not ready yet. Please wait for ingestion to complete.",
                             "status": doc["status"]
                         }, status_code=202)
                     filter_metadata["document_id"] = doc['id']
             except Exception as e:
                 logging.warning(f"Status check failed: {e}")

        result = await qa_pipeline.answer_question(
            request.question, 
            top_k=settings.RETRIEVAL_TOP_K,
            filter_metadata=filter_metadata if filter_metadata else None,
            history=request.history
        )
        return JSONResponse(content=result)
    except Exception as e:
        logging.error(f"Question processing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ask/stream", tags=["Query"], summary="Ask Question (Streaming)")
async def ask_question_stream(request: QuestionRequest):
    try:
        filter_metadata = {}
        if request.document_id: filter_metadata["document_id"] = request.document_id
        if request.company_name: filter_metadata["company_name"] = request.company_name
        if request.fiscal_year: filter_metadata["fiscal_year"] = request.fiscal_year

        # Readiness Check
        if (request.company_name and request.fiscal_year) or request.document_id:
             supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
             query = supabase.table("documents_catalog").select("id", "status")
             if request.document_id:
                 query = query.eq("id", request.document_id)
             else:
                 query = query.ilike("company_name", request.company_name).eq("fiscal_year", request.fiscal_year).limit(1)
             
             res = query.execute()
             if res.data and res.data[0]["status"] != "ingested":
                 raise HTTPException(status_code=202, detail="Document not ready")

        from fastapi.responses import StreamingResponse
        return StreamingResponse(
            qa_pipeline.answer_question_stream(
                request.question, 
                top_k=settings.RETRIEVAL_TOP_K,
                filter_metadata=filter_metadata if filter_metadata else None,
                history=request.history
            ),
            media_type="text/event-stream"
        )
    except Exception as e:
        logging.error(f"Streaming question failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/library", tags=["Library"], summary="List All Documents")
async def list_library():
    try:
        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        resp = supabase.table("documents_catalog").select("*").order("created_at", desc=True).execute()
        return JSONResponse(content=resp.data)
    except Exception as e:
        logging.error(f"Library fetch failed: {e}")
        return JSONResponse(content=[], status_code=500)

@app.post("/library/delete", tags=["Library"], summary="Delete Document")
async def delete_document(request: Dict[str, Any]):
    doc_id = request.get("id")
    if not doc_id:
        raise HTTPException(status_code=400, detail="Missing document id")
    try:
        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        supabase.table("documents_catalog").delete().eq("id", doc_id).execute()
        return {"status": "success", "message": f"Document {doc_id} deleted"}
    except Exception as e:
        logging.error(f"Deletion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- MODULAR AGENT ENDPOINTS (FOR TESTING) ---

@app.post("/agents/document-analyzer", tags=["Modular Agents"], summary="Agent 1: Direct File Analysis")
async def agent_direct_analyze(file: UploadFile = File(...), company_name: str = Form("Test"), fiscal_year: str = Form("2024")):
    """
    Directly invokes Agent 1 for text extraction.
    """
    from rag_agents.agent_document import DocumentAnalyzerAgent
    temp_path = f"modular_test_{file.filename}"
    with open(temp_path, "wb") as f: f.write(await file.read())
    agent = DocumentAnalyzerAgent()
    try:
        result = await agent.run({"pdf_path": temp_path, "company_name": company_name, "fiscal_year": fiscal_year})
        return result
    finally:
        if os.path.exists(temp_path): os.remove(temp_path)

@app.post("/agents/metadata-intelligence", tags=["Modular Agents"], summary="Agent 2: Metadata Enrichment")
async def agent_direct_metadata(chunks: List[Dict[str, Any]]):
    """
    Directly invokes Agent 2 for chunk enrichment.
    """
    from rag_agents.agent_metadata import MetadataIntelligenceAgent
    agent = MetadataIntelligenceAgent()
    return agent.run(chunks)

@app.post("/agents/insight-synthesizer", tags=["Modular Agents"], summary="Agent 4: Answer Synthesis")
async def agent_direct_insight(request: QuestionRequest):
    """
    Directly invokes Agent 4 / QA Synthesis logic.
    """
    from rag.synthesis import synthesize_answer
    # Mock some chunks if missing? No, user should provide them for direct test.
    # Actually Agent 4 Agent class wrap this.
    from rag_agents.agent_insight import InsightSynthesizerAgent
    agent = InsightSynthesizerAgent()
    # Mock context package
    context = {"question": request.question, "chunks": [], "history": request.history or []}
    return await agent.run(context)

# ---------------------------------------------

@app.get("/metrics/performance")
async def get_performance_metrics():
    try:
        stats = qa_pipeline.get_performance_stats()
        return JSONResponse(content=stats)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/metrics/clear")
async def clear_performance_metrics():
    qa_pipeline.metrics_history.clear()
    return {"status": "success"}

if __name__ == "__main__":
    # FastAPI
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
