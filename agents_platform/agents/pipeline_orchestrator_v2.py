import uuid
import logging
import os
import shutil
from typing import Dict, Any, List, Optional
from fastapi import UploadFile
from models.schemas import MetadataRequest, EmbeddingItem
from agents.document_extractor.service import agent_v2 as extractor_agent
from agents.metadata_agent.service import agent as metadata_agent
from agents.embedding_agent.service import agent as embedding_agent
from core.config import settings

logger = logging.getLogger("PipelineOrchestratorV2")

class PipelineOrchestratorV2:
    """
    Enhanced Pipeline Orchestrator with:
    - Binary file input (UploadFile)
    - Intelligent metadata generation (LLM-powered)
    - Smart chunking
    - Embedding storage
    """
    
    @staticmethod
    async def run_from_upload(
        file: UploadFile,
        bucketname: Optional[str] = None,
        token: Optional[str] = None,
        company_id: Optional[str] = None,
        fiscal_year: Optional[str] = None,
        correlation_id: Optional[str] = None
    ) -> Dict[str, Any]:
        
        cid = correlation_id or str(uuid.uuid4())
        logger.info(f"[{cid}] Starting intelligent pipeline for {file.filename}")
        
        steps_executed = []
        temp_path = None
        
        try:
            # Step 1: Document Extraction with Intelligent Metadata
            logger.info(f"[{cid}] Step 1: Extraction + Intelligent Metadata")
            
            extraction_result = await extractor_agent.process(
                file=file,
                bucketname=bucketname,
                token=token,
                lite_llm_api_key=None,  # Uses env config
                lite_llm_model=None,    # Uses env config
                correlation_id=cid
            )
            
            doc_contract = extraction_result.document
            summary = extraction_result.summary
            global_metadata = doc_contract.global_metadata
            
            steps_executed.append("extraction")
            steps_executed.append("intelligent_metadata")
            
            # Step 2: Smart Chunking & Metadata Enrichment
            logger.info(f"[{cid}] Step 2: Chunking + Metadata Enrichment")
            
            all_metadata = []
            chunks_for_embedding = []
            
            for idx, page in enumerate(doc_contract.pages):
                content = "\n".join(page.text_blocks)
                if not content or len(content.strip()) < 10:
                    continue
                
                # Create metadata request
                meta_req = MetadataRequest(
                    chunk_id=len(all_metadata),
                    content=content,
                    unit_id=page.unit_id,
                    source_type=doc_contract.file_extension,
                    document_id=doc_contract.document_id,
                    category=doc_contract.detected_category
                )
                
                # Process metadata (adds language detection, PII redaction, etc.)
                meta_res = metadata_agent.process_metadata(meta_req, correlation_id=cid)
                
                # Enrich with global intelligent metadata
                if global_metadata:
                    meta_res["global_topics"] = global_metadata.key_topics or []
                    meta_res["global_sentiment"] = global_metadata.sentiment
                    meta_res["document_type"] = global_metadata.document_type_refined
                
                all_metadata.append(meta_res)
                
                # Prepare for embedding
                chunks_for_embedding.append(EmbeddingItem(
                    content=content,
                    metadata=meta_res
                ))
            
            steps_executed.append("chunking")
            steps_executed.append("metadata_enrichment")
            
            # Step 3: Embedding & Vector Storage
            logger.info(f"[{cid}] Step 3: Embedding + Storage")
            
            if chunks_for_embedding:
                embed_res = embedding_agent.store(chunks_for_embedding, correlation_id=cid)
                steps_executed.append("embedding")
            else:
                embed_res = {"inserted": 0, "failed": 0, "message": "No content to embed"}
            
            # Build comprehensive response
            return {
                "correlation_id": cid,
                "status": "completed",
                "document_id": doc_contract.document_id,
                "schema_version": doc_contract.schema_version,
                "category": doc_contract.detected_category,
                "steps": steps_executed,
                "results": {
                    "extraction": {
                        "pages": len(doc_contract.pages),
                        "file_type": doc_contract.file_type,
                        "file_name": doc_contract.file_name
                    },
                    "intelligent_metadata": {
                        "key_topics": global_metadata.key_topics if global_metadata else [],
                        "entities": global_metadata.entities if global_metadata else {},
                        "sentiment": global_metadata.sentiment if global_metadata else "neutral",
                        "document_type_refined": global_metadata.document_type_refined if global_metadata else None,
                        "confidence_score": global_metadata.confidence_score if global_metadata else 0.0
                    },
                    "summary": {
                        "text": summary.summary_text if summary else "",
                        "highlights": summary.highlights if summary else [],
                        "recommended_actions": summary.recommended_actions if summary else []
                    },
                    "chunking": {
                        "total_chunks": len(all_metadata),
                        "avg_chunk_length": sum(len(c.content) for c in chunks_for_embedding) / max(len(chunks_for_embedding), 1)
                    },
                    "embedding": embed_res,
                    "processing_stats": {
                        "duration_seconds": extraction_result.processing_stats.duration_seconds if extraction_result.processing_stats else 0,
                        "tables_extracted": extraction_result.processing_stats.tables_extracted if extraction_result.processing_stats else 0,
                        "images_extracted": extraction_result.processing_stats.images_extracted if extraction_result.processing_stats else 0
                    }
                }
            }
            
        except Exception as e:
            logger.error(f"[{cid}] Pipeline failed at {steps_executed[-1] if steps_executed else 'start'}: {e}", exc_info=True)
            return {
                "correlation_id": cid,
                "status": "failed",
                "failed_at": steps_executed[-1] if steps_executed else "initialization",
                "error": str(e),
                "steps_completed": steps_executed
            }
