import uuid
import logging
from typing import Dict, Any, List, Optional
from models.schemas import DocExtractorRequest, MetadataRequest, EmbeddingItem, InsightRequest
from agents.document_extractor.service import agent as extractor_agent
from agents.metadata_agent.service import agent as metadata_agent
from agents.embedding_agent.service import agent as embedding_agent

logger = logging.getLogger("PipelineOrchestrator")

class PipelineOrchestrator:
    """
    Orchestrates multiple agents to perform a full document intelligence pipeline.
    Stateless and reusable.
    """
    
    @staticmethod
    async def run(file_path: str, company_id: Optional[str] = None, fiscal_year: Optional[str] = None) -> Dict[str, Any]:
        correlation_id = str(uuid.uuid4())
        logger.info(f"[{correlation_id}] Starting full pipeline for {file_path}")
        
        steps_executed = []
        try:
            # 1. Extraction
            extract_req = DocExtractorRequest(file_path=file_path, company_id=company_id, fiscal_year=fiscal_year)
            doc_contract = await extractor_agent.extract(extract_req, correlation_id=correlation_id)
            steps_executed.append("extractor")
            
            # 2. Metadata & Chunking Analysis
            # For simplicity, we process each page/unit
            all_metadata = []
            chunks_for_embedding = []
            
            for page in doc_contract.pages:
                content = "\n".join(page.text_blocks)
                if not content: continue
                
                meta_req = MetadataRequest(
                    chunk_id=len(all_metadata),
                    content=content,
                    unit_id=page.unit_id,
                    source_type=doc_contract.file_extension,
                    document_id=doc_contract.document_id,
                    category=doc_contract.detected_category
                )
                
                meta_res = metadata_agent.process_metadata(meta_req, correlation_id=correlation_id)
                all_metadata.append(meta_res)
                
                chunks_for_embedding.append(EmbeddingItem(
                    content=content,
                    metadata=meta_res
                ))
            
            steps_executed.append("metadata")
            
            # 3. Embedding & Store
            if chunks_for_embedding:
                embed_res = embedding_agent.store(chunks_for_embedding, correlation_id=correlation_id)
                steps_executed.append("embedding")
            else:
                embed_res = {"inserted": 0, "message": "No content to embed"}
            
            return {
                "correlation_id": correlation_id,
                "status": "completed",
                "document_id": doc_contract.document_id,
                "schema_version": doc_contract.schema_version,
                "category": doc_contract.detected_category,
                "steps": steps_executed,
                "results": {
                    "extraction": {
                        "pages": len(doc_contract.pages),
                        "file_type": doc_contract.file_type
                    },
                    "metadata": {
                        "total_chunks": len(all_metadata)
                    },
                    "embedding": embed_res
                }
            }
            
        except Exception as e:
            logger.error(f"[{correlation_id}] Pipeline failed at {steps_executed[-1] if steps_executed else 'start'}: {e}")
            return {
                "correlation_id": correlation_id,
                "status": "failed",
                "failed_at": steps_executed[-1] if steps_executed else "initialization",
                "error": str(e),
                "steps_completed": steps_executed
            }
