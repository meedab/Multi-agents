from fastapi import APIRouter, HTTPException, UploadFile, Form, File, Depends
from models.schemas import ExtendedAgentResponse, DocumentContract, GlobalMetadata, DocumentSummary, ProcessingStats
from agents.document_router import DocumentRouter
from agents.document_extractor.utils import upload_image_to_external, generate_llm_summary
from core.config import settings
from utils.agent_base import AgentBase
import os
import shutil
import uuid
import time
import logging
import asyncio
from typing import Optional

router = APIRouter()

class DocumentExtractorAgentV2(AgentBase):
    def __init__(self):
        super().__init__(name="content_extractor", version="2.0")
        self.router = DocumentRouter()

    async def process(
        self,
        file: UploadFile,
        bucketname: Optional[str],
        token: Optional[str],
        lite_llm_api_key: Optional[str],
        lite_llm_model: Optional[str],
        correlation_id: str,
        skip_images: bool = False
    ) -> ExtendedAgentResponse:
        
        start_time = time.time()
        temp_path = None
        
        try:
            # 1. Save and Validate
            ext = os.path.splitext(file.filename)[1].lower()
            temp_name = f"{correlation_id}_{uuid.uuid4()}{ext}"
            os.makedirs(settings.TEMP_STORAGE_PATH, exist_ok=True)
            temp_path = os.path.join(settings.TEMP_STORAGE_PATH, temp_name)
            
            with open(temp_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            
            # 2. Routing
            route = self.router.route(temp_path)
            strategy = route["processing_strategy"]
            logger_extra = {"correlation_id": correlation_id, "file_name": file.filename, "strategy": strategy}
            self.logger.info(f"Processing {file.filename} with strategy {strategy}", extra=logger_extra)
            if skip_images:
                self.logger.info(f"[{correlation_id}] Skipping image extraction as requested")

            # 3. Extraction (Dispatcher)
            contract: DocumentContract = None
            loader_result = None
            loop = asyncio.get_event_loop()
            
            if "pdf" in route["file_type"] or ext == ".pdf":
                 from agents.document_extractor.pdf_loader import load_pdf
                 loader_result = await loop.run_in_executor(None, lambda: load_pdf(temp_path, skip_images=skip_images))
                 
            elif route["detected_category"] == "spreadsheet" or "excel" in route["file_type"] or "spreadsheet" in route["file_type"]:
                 from agents.document_extractor.excel_loader import load_excel
                 loader_result = await loop.run_in_executor(None, load_excel, temp_path)
                 
            elif route["detected_category"] == "presentation" or "presentation" in route["file_type"] or ext in [".ppt", ".pptx"]:
                 from agents.document_extractor.ppt_loader import load_ppt
                 loader_result = await loop.run_in_executor(None, load_ppt, temp_path)
                 
            elif "image" in route["file_type"]:
                 from agents.document_extractor.image_loader import load_image
                 loader_result = await loop.run_in_executor(None, load_image, temp_path)

            elif any(t in route["file_type"] for t in ["zip", "x-tar", "x-gzip", "compressed"]) or ext in [".zip", ".tar", ".gz"]:
                 from agents.document_extractor.archive_loader import load_archive
                 loader_result = await load_archive(temp_path)

            elif "text" in route["file_type"] or ext in [".md", ".markdown", ".txt", ".html", ".htm", ".log"]:
                 from agents.document_extractor.web_loader import load_html_markdown
                 f_type = ext.lstrip('.') or "txt"
                 loader_result = await loop.run_in_executor(None, lambda: load_html_markdown(temp_path, file_type=f_type))
                 
            elif "word" in route["file_type"] or "wordprocessing" in route["file_type"] or ext in [".doc", ".docx"]:
                 from agents.document_extractor.word_loader import load_word
                 loader_result = await loop.run_in_executor(None, load_word, temp_path)
                 
            else:
                 # Generic fallback: try to read as text
                 self.logger.warning(f"Unknown file type {route['file_type']}, attempting generic text extraction")
                 try:
                     with open(temp_path, 'r', encoding='utf-8', errors='ignore') as f:
                         content = f.read()
                     loader_result = {
                         "document_id": str(uuid.uuid4()),
                         "source_type": "generic",
                         "units": [{
                             "unit_id": str(uuid.uuid4()),
                             "unit_type": "page",
                             "title": None,
                             "text_blocks": [content] if content else ["[Empty or binary file]"],
                             "tables": [],
                             "images": []
                         }]
                     }
                 except Exception as e:
                     self.logger.error(f"Generic text extraction failed: {e}")
                     loader_result = {
                         "document_id": str(uuid.uuid4()),
                         "source_type": "unknown",
                         "units": [{
                             "unit_id": str(uuid.uuid4()),
                             "unit_type": "page",
                             "title": None,
                             "text_blocks": [f"[Unsupported file type: {route['file_type']}]"],
                             "tables": [],
                             "images": []
                         }]
                     }

            if not loader_result:
                raise RuntimeError("Extraction yielded no result")

            # 4. Normalize to Contract
            pages = loader_result.get("units", []) or loader_result.get("pages", [])
            
            contract = DocumentContract(
                document_id=loader_result.get("document_id", str(uuid.uuid4())),
                file_name=file.filename,
                file_type=route["file_type"],
                file_extension=ext,
                detected_category=route["detected_category"],
                language=["fr"],
                pages=pages
            )

            # 5. Image Uploads (ONLY if images present AND bucket/token provided)
            images_extracted_count = 0
            tasks = []
            
            for page in contract.pages:
                for img in page.images:
                    images_extracted_count += 1
                    local_p = img.image_path if hasattr(img, 'image_path') else None
                    
                    # Only attempt upload if we have credentials
                    if local_p and os.path.exists(local_p) and bucketname and token:
                         task = upload_image_to_external(
                             image_path=local_p,
                             bucketname=bucketname,
                             token=token,
                             original_name=os.path.basename(local_p)
                         )
                         tasks.append((img, task))
                    elif local_p:
                         # No upload creds provided, mark as skipped-local
                         setattr(img, "upload_status", "skipped-local")

            # Await uploads
            if tasks:
                results = await asyncio.gather(*[t[1] for t in tasks], return_exceptions=True)
                for (img, _), res in zip(tasks, results):
                    if isinstance(res, str) and res.startswith("http"):
                        img.image_path = res # Replace local path with URL
                        setattr(img, "upload_status", "success")
                    else:
                        setattr(img, "upload_status", "failed")

            # 6. Summary & Global Stats
            doc_text = "\n".join(["\n".join(p.text_blocks) for p in contract.pages])
            
            global_meta = GlobalMetadata(
                document_id=contract.document_id,
                page_count=len(contract.pages),
                detected_category=contract.detected_category,
                language=contract.language,
                tables_count=sum(len(p.tables) for p in contract.pages),
                images_count=images_extracted_count,
                extraction_duration_seconds=time.time() - start_time
            )
            
            contract.global_metadata = global_meta
            
            # Use provided or default settings for LLM
            summary_data = await generate_llm_summary(
                doc_text_snippets=doc_text[:10000],
                global_meta=global_meta.dict(),
                api_key=lite_llm_api_key,
                model=lite_llm_model      
            )
            
            # Generate Intelligent Metadata (LLM-Enhanced)
            from agents.document_extractor.intelligent_metadata import generate_intelligent_metadata
            intelligent_meta = await generate_intelligent_metadata(
                doc_text=doc_text,
                summary_text=summary_data.get("summary_text", ""),
                detected_category=contract.detected_category,
                file_name=file.filename
            )
            
            # Enrich global_metadata with intelligent fields
            global_meta.key_topics = intelligent_meta.get("key_topics")
            global_meta.entities = intelligent_meta.get("entities")
            global_meta.sentiment = intelligent_meta.get("sentiment")
            global_meta.document_type_refined = intelligent_meta.get("document_type_refined")
            global_meta.confidence_score = intelligent_meta.get("confidence_score")
            
            processing_stats = ProcessingStats(
                duration_seconds=global_meta.extraction_duration_seconds,
                pages_processed=global_meta.page_count,
                tables_extracted=global_meta.tables_count,
                images_extracted=global_meta.images_count
            )

            contract.global_metadata = global_meta
            
            return ExtendedAgentResponse(
                 agent_name=self.name,
                 agent_version=self.version,
                 correlation_id=correlation_id,
                 document=contract,
                 summary=DocumentSummary(**summary_data),
                 processing_stats=processing_stats
            )
            
        except Exception as e:
            self.log_error(f"Processing failed for {file.filename}", e, correlation_id)
            raise HTTPException(status_code=500, detail={"error": str(e), "correlation_id": correlation_id})
            
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except: pass

agent_v2 = DocumentExtractorAgentV2()

# Adapter for internal compatibility (PipelineOrchestrator)
agent = agent_v2
async def extract_adapter(request, correlation_id=None, skip_images=False):
    filename = os.path.basename(request.file_path)
    f = open(request.file_path, "rb")
    upload_file = UploadFile(file=f, filename=filename)
    try:
         res = await agent_v2.process(
             file=upload_file,
             bucketname=None, 
             token=None,
             lite_llm_api_key=None,
             lite_llm_model=None,
             correlation_id=correlation_id or uuid.uuid4(),
             skip_images=skip_images
         )
         return res.document
    finally:
         f.close()
agent.extract = extract_adapter


@router.post("/agents/document-extractor", tags=["Agents"])
async def document_extractor_endpoint(
    file: UploadFile = File(...),
    bucketname: Optional[str] = Form(None), 
    token: Optional[str] = Form(None),      
    correlation_id: Optional[str] = Form(None),
    skip_images: bool = Form(False)
):
    """
    Production-grade Document Extraction Endpoint.
    Handles Upload > Route > Extract > Encode > Summarize.
    """
    cid = correlation_id or str(uuid.uuid4())
    
    if not file:
        raise HTTPException(status_code=400, detail="Missing file")
        
    return await agent_v2.process(
        file=file,
        bucketname=bucketname,
        token=token,
        lite_llm_api_key=None,
        lite_llm_model=None,
        correlation_id=cid,
        skip_images=skip_images
    )
