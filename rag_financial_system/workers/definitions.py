
import logging
import os
import json
import time
from typing import Any, Dict
from bullmq import Job
from supabase import create_client

from config import settings
from queue_factory import get_queue, QUEUES
from rag_agents.agent_document import DocumentAnalyzerAgent
from rag_agents.agent_metadata import MetadataIntelligenceAgent
from rag_agents.agent_embedding import EmbeddingAgent
from ingest.chunking import DocumentChunker

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("Worker")

# Data Persistence Utils
PIPELINE_DATA_DIR = os.path.join(settings.BASE_DIR, "pipeline_data")
os.makedirs(PIPELINE_DATA_DIR, exist_ok=True)

def save_job_artifact(doc_id: int, step_name: str, data: Any) -> str:
    timestamp = int(time.time())
    filename = f"{doc_id}_{step_name}_{timestamp}.json"
    path = os.path.join(PIPELINE_DATA_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return path

def load_job_artifact(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def update_catalog_status(doc_id: int, progress: int, status: str):
    try:
        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        supabase.table("documents_catalog").update({
            "progress": progress,
            "status": status
        }).eq("id", doc_id).execute()
    except Exception as e:
        logger.error(f"Failed to update status for {doc_id}: {e}")

# ==========================================
# WORKER 1: Extract Document
# ==========================================
async def extract_document_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    pdf_path = data.get("pdf_path")
    company = data.get("company_name")
    year = data.get("fiscal_year")
    
    logger.info(f"[{doc_id}] Starting Extraction: {pdf_path}")
    update_catalog_status(doc_id, 10, "extracting")

    try:
        agent = DocumentAnalyzerAgent()
        result = await agent.run({
            "pdf_path": pdf_path,
            "company_name": company,
            "fiscal_year": year
        })
        
        # Save result
        artifact_path = save_job_artifact(doc_id, "extraction", result)
        
        # Enqueue Next
        next_q = get_queue("ocr")
        await next_q.add("process_images", {
            "document_id": doc_id,
            "extraction_artifact": artifact_path,
            "company_name": company,
            "fiscal_year": year
        }, opts={"attempts": 3, "backoff": {"type": "exponential", "delay": 2000}})
        return {"status": "success", "artifact": artifact_path}
    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        update_catalog_status(doc_id, 0, "failed_extraction")
        raise e

# ==========================================
# WORKER 2: Process Images & OCR
# ==========================================
async def process_images_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    artifact_path = data.get("extraction_artifact")
    company = data.get("company_name")
    year = data.get("fiscal_year")
    
    logger.info(f"[{doc_id}] Starting OCR/Image Processing")
    update_catalog_status(doc_id, 30, "processing_images")

    supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    extraction_data = load_job_artifact(artifact_path)
    
    pages = extraction_data.get("pages", [])
    processed_assets = []
    
    from rag_utils.image_utils import extract_text_from_image
    
    # Process images inside pages (OCR & Upload)
    # This logic matches app.py's ThreadPool but simplified for clarity in async worker
    # In production, this loop should be concurrent or use asyncio
    
    for page in pages:
        p_num = page["page"]
        for img in page.get("images", []):
            try:
                # 1. Upload
                img_path = img["image_path"]
                f_name = os.path.basename(img_path)
                s_path = f"{company}/{year}/{f_name}"
                
                with open(img_path, "rb") as f:
                    supabase.storage.from_(settings.SUPABASE_STORAGE_BUCKET).upload(
                        path=s_path,
                        file=f,
                        file_options={"content-type": "image/jpeg", "upsert": "true"}
                    )
                public_url = supabase.storage.from_(settings.SUPABASE_STORAGE_BUCKET).get_public_url(s_path)
                
                # 2. OCR
                with open(img_path, "rb") as f:
                    ocr_text = extract_text_from_image(f.read())
                    
                processed_assets.append({
                    "page": p_num,
                    "image_url": public_url,
                    "ocr_text": ocr_text,
                    "asset_type": img.get("image_type", "unknown")
                })
            except Exception as e:
                logger.warning(f"Failed to process image {img}: {e}")

    # Add processed assets to data
    extraction_data["processed_assets"] = processed_assets
    
    # Save
    new_artifact = save_job_artifact(doc_id, "ocr_processed", extraction_data)
    
    # Enqueue Next
    next_q = get_queue("chunk")
    await next_q.add("chunk_document", {
        "document_id": doc_id,
        "ocr_artifact": new_artifact,
        "company_name": company,
        "fiscal_year": year
    }, opts={"attempts": 3, "backoff": {"type": "exponential", "delay": 2000}})
    return {"status": "success", "assets_count": len(processed_assets)}

# ==========================================
# WORKER 3: Chunk Document
# ==========================================
async def chunk_document_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    artifact_path = data.get("ocr_artifact")
    
    logger.info(f"[{doc_id}] Starting Chunking")
    update_catalog_status(doc_id, 45, "chunking")
    
    doc_data = load_job_artifact(artifact_path)
    pages = doc_data.get("pages", [])
    assets = doc_data.get("processed_assets", [])
    
    # Use Logic from Chunking Class
    chunker = DocumentChunker()
    
    # 1. Text Chunks
    # Need to massage 'pages' into expected format for chunker
    # Chunker expects [{'text':..., 'page_number':...}]
    mapped_pages = [{"text": p["text"], "page_number": p["page"]} for p in pages]
    
    base_meta = {
        "document_id": doc_id,
        "company_name": data.get("company_name"),
        "fiscal_year": data.get("fiscal_year")
    }
    
    text_chunks = chunker.chunk_text_pages(mapped_pages, base_meta)
    
    # 2. OCR Chunks
    # Chunker expects [{'ocr_text':..., 'page_number':..., 'public_url':...}]
    mapped_ocr = [{
        "ocr_text": a.get("ocr_text"), 
        "page_number": a["page"],
        "public_url": a["image_url"],
        "confidence_level": 0.95
    } for a in assets if a.get("ocr_text")]
    
    ocr_chunks = chunker.chunk_ocr_results(mapped_ocr, base_meta)
    
    all_chunks = chunker.merge_chunks(text_chunks, ocr_chunks)
    
    # Save
    chunk_artifact = save_job_artifact(doc_id, "chunks", {
        "chunks": all_chunks, 
        "assets_raw": assets,
        "global_metadata": doc_data.get("global_metadata")
    })
    
    # Enqueue Next
    next_q = get_queue("metadata")
    await next_q.add("generate_metadata", {
        "document_id": doc_id,
        "chunk_artifact": chunk_artifact,
        "company_name": data.get("company_name"),
        "fiscal_year": data.get("fiscal_year")
    }, opts={"attempts": 3, "backoff": {"type": "exponential", "delay": 2000}})
    return {"status": "success", "chunk_count": len(all_chunks)}

# ==========================================
# WORKER 4: Generate Metadata (Agent 2)
# ==========================================
async def generate_metadata_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    artifact_path = data.get("chunk_artifact")
    
    logger.info(f"[{doc_id}] Starting Metadata Generation")
    update_catalog_status(doc_id, 60, "generating_metadata")
    
    input_data = load_job_artifact(artifact_path)
    chunks = input_data["chunks"]
    global_metadata = input_data.get("global_metadata")
    
    agent = MetadataIntelligenceAgent()
    enriched_chunks = agent.run(chunks, global_metadata=global_metadata)
    
    # Update artifact
    input_data["chunks"] = enriched_chunks
    enriched_artifact = save_job_artifact(doc_id, "metadata_enriched", input_data)
    
    # Enqueue Output
    next_q = get_queue("embedding")
    await next_q.add("generate_embeddings", {
        "document_id": doc_id,
        "enriched_artifact": enriched_artifact,
        "company_name": data.get("company_name"),
        "fiscal_year": data.get("fiscal_year")
    }, opts={"attempts": 3, "backoff": {"type": "exponential", "delay": 2000}})
    return {"status": "success"}

# ==========================================
# WORKER 5: Generate Embeddings (Agent 3)
# ==========================================
async def generate_embeddings_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    artifact_path = data.get("enriched_artifact")
    
    logger.info(f"[{doc_id}] Starting Embedding Generation")
    update_catalog_status(doc_id, 80, "embedding")
    
    input_data = load_job_artifact(artifact_path)
    chunks = input_data["chunks"]
    
    # Agent 3 run() method actually inserts into Supabase internally in the current code!
    # "res = self.supabase.table("financial_documents").insert(data_to_insert).execute()"
    # The architecture says "Worker is embedding_worker... Output: Vector persistence".
    # And there is a subsequent step "persist_assets". 
    # If Agent 3 already persists, then persist_assets might be redundant for text, 
    # but maybe "persist_assets" is for the *Image Assets* metadata?
    # In app.py: 
    # 2b. Batch vectorizing image assets... insert assets...
    # 4. Embedding (Agent 3) inserts chunks.
    
    # I should separate them or keep it consistent. 
    # I will modify Agent 3 usage or let it persist.
    # To stick to "Flow", Agent 3 runs, does embeddings. 
    # If Agent 3 persists internally, that's fine.
    
    def prog_cb(p, msg):
        pass # Optional update
        
    agent = EmbeddingAgent()
    result = agent.run(chunks, progress_callback=prog_cb)
    
    # Agent 3 returns {inserted: N, failed: N}
    
    # Pass along for asset persistence (if not done yet)
    # in app.py logic, assets were inserted BEFORE chunks. 
    # Here we can do it AFTER or concurrently.
    # The flow says "generate_embeddings -> persist_assets".
    # So I will persist the ASSETS (images in `document_assets` table) in the next step.
    # The text vectors are persisted by Agent 3 here (as per current Agent 3 code).
    
    next_q = get_queue("persist")
    await next_q.add("persist_assets", {
        "document_id": doc_id,
        "enriched_artifact": artifact_path, 
        "embedding_result": result,
        "company_name": data.get("company_name"),
        "fiscal_year": data.get("fiscal_year")
    }, opts={"attempts": 3, "backoff": {"type": "exponential", "delay": 2000}})
    return {"status": "success", "result": result}
    
# ==========================================
# WORKER 6: Persist Assets
# ==========================================
async def persist_assets_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    artifact_path = data.get("enriched_artifact")
    
    logger.info(f"[{doc_id}] Persisting Image Assets")
    update_catalog_status(doc_id, 90, "persisting_assets")
    
    input_data = load_job_artifact(artifact_path)
    assets_raw = input_data.get("assets_raw", [])
    
    supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    
    db_assets = []
    # In a real scenario, we'd generate embeddings for these assets too if not done.
    # App.py did generate embeddings for assets. 
    # Let's do it here or assume previous step did it.
    # For simplicity, I'll skip asset embedding here or implement simplified version.
    # Or import embedding utils.
    
    from rag_utils.embedding_utils import get_embeddings
    
    valid_assets = [a for a in assets_raw if a.get("ocr_text") and len(a["ocr_text"]) > 5]
    texts = [a["ocr_text"] for a in valid_assets]
    
    asset_embeddings = []
    if texts:
        try:
             # This uses OpenAI/LiteLLM
             asset_embeddings = get_embeddings(texts, settings.EMBEDDING_MODEL, settings.LITELLM_API_KEY, settings.LITELLM_API_BASE)
        except Exception as e:
            logger.error(f"Asset embedding failed: {e}")
            
    # Map back
    emb_iter = iter(asset_embeddings)
    for a in assets_raw:
        emb = None
        if a in valid_assets:
            try:
                emb = next(emb_iter)
            except StopIteration:
                pass
        
        db_assets.append({
            "document_id": doc_id,
            "company_name": data.get("company_name"), # Passed in job data? 
            # Wait, 'company' wasn't passed from embed step explicitly but check artifact or job persistence.
            # I need to ensure company/year is passed through the chain.
            # I put them in job data in previous steps.
            # Let's fix process_embeddings_worker to pass them.
            # Ah, in previous step I passed 'enriched_artifact' but not company/year in args?
            # I should verify.
            # actually I did not pass company/year in generate_embeddings_worker -> persist_assets.
            # Fixed below in Logic Fix.
            "company_name": job.data.get("company_name", "Unknown"), 
            "fiscal_year": job.data.get("fiscal_year", "Unknown"),
            "page": a["page"],
            "asset_type": a["asset_type"],
            "image_url": a["image_url"],
            "extracted_text": a["ocr_text"],
            "confidence": 0.95,
            "embedding": emb
        })
        
    if db_assets:
        supabase.table("document_assets").insert(db_assets).execute()
        
    next_q = get_queue("insight")
    await next_q.add("generate_insights", {
        "document_id": doc_id,
        "enriched_artifact": artifact_path,
        "company_name": data.get("company_name"),
        "fiscal_year": data.get("fiscal_year")
    }, opts={"attempts": 3, "backoff": {"type": "exponential", "delay": 2000}})
    return {"status": "success", "count": len(db_assets)}

# ==========================================
# WORKER 7: Generate Insights (Agent 4)
# ==========================================
async def generate_insights_worker(job: Job, token: str):
    data = job.data
    doc_id = data.get("document_id")
    artifact_path = data.get("enriched_artifact")
    
    logger.info(f"[{doc_id}] Generating Document Insights (Agent 4)")
    update_catalog_status(doc_id, 95, "generating_insights")
    
    from rag_agents.agent_insight import InsightSynthesizerAgent
    
    # During ingestion, we generate a high-level summary as an "insight"
    input_data = load_job_artifact(artifact_path)
    chunks = input_data.get("chunks", [])
    summary_context = chunks[:15]
    
    agent = InsightSynthesizerAgent()
    try:
        context_package = {
            "question": "Provide a comprehensive analysis of this document, highlighting key data points and conclusions.",
            "chunks": summary_context,
            "data_insights": {}, 
            "history": []
        }
        insight_result = await agent.run(context_package)
        
        insight_artifact = save_job_artifact(doc_id, "document_insights", insight_result)
        
        supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        supabase.table("documents_catalog").update({
            "summary": insight_result.get("summary", ""),
            "insights_blob": insight_result 
        }).eq("id", doc_id).execute()
        
    except Exception as e:
        logger.error(f"Insight generation failed: {e}")
        
    next_q = get_queue("finalize")
    await next_q.add("finalize_document", {
        "document_id": doc_id
    }, opts={"attempts": 5, "backoff": {"type": "exponential", "delay": 1000}})
    
    return {"status": "success"}

# ==========================================
# WORKER 8: Finalize
# ==========================================
async def finalize_document_worker(job: Job, token: str):
    doc_id = job.data.get("document_id")
    logger.info(f"[{doc_id}] Finalizing")
    
    supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    supabase.table("documents_catalog").update({
        "progress": 100,
        "status": "ingested"
    }).eq("id", doc_id).execute()
    
    return {"status": "completed"}
