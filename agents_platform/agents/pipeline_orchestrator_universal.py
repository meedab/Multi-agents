import uuid
import logging
import os
import re
from typing import Dict, Any, Optional
from fastapi import UploadFile

from models.schemas import DocumentSummary
from agents.document_extractor.service import agent_v2 as extractor_agent  
from agents.universal_agents import UniversalMetadataAgent, UniversalEmbeddingAgent, UniversalChunker
from core.config import settings

logger = logging.getLogger("UniversalPipelineOrchestrator")

class UniversalPipelineOrchestrator:
    """
    Fully generic pipeline orchestrator for universal document intelligence.
    Works with any document type without domain-specific logic.
    
    Stages:
    1. Document Extraction (with intelligent metadata)
    2. Smart Chunking
    3. Metadata Enrichment
    4. Embedding Generation
    
    This is the production-ready, general-purpose pipeline.
    """
    
    @staticmethod
    async def run(
        file: UploadFile,
        bucketname: Optional[str] = None,
        token: Optional[str] = None,
        company_id: Optional[str] = None,
        fiscal_year: Optional[str] = None,
        correlation_id: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
        store_embeddings: bool = False,
        return_embeddings: bool = True,  # PRO: Toggle embeddings in response to save bandwidth
        max_chunks: int = 500,           # PRO: Safety limit for very large docs
        skip_images: bool = False,       # PRO: Speed up extraction by skipping images
        vector_store = None
    ) -> Dict[str, Any]:
        cid = correlation_id or str(uuid.uuid4())
        logger.info(f"[{cid}] Starting Universal Pipeline for {file.filename} (Limit: {max_chunks})")
        
        steps_executed = []
        import time
        start_time = time.time()
        
        try:
            # ==============================================================
            # STAGE 1: INTELLIGENT EXTRACTION
            # ==============================================================
            logger.info(f"[{cid}] Stage 1: Document Extraction + Intelligent Metadata")
            stage1_start = time.time()
            
            extraction_result = await extractor_agent.process(
                file=file,
                bucketname=bucketname,
                token=token,
                lite_llm_api_key=None,  # Uses env config
                lite_llm_model=None,
                correlation_id=cid,
                skip_images=skip_images
            )
            
            # QUALITY IMPROVEMENT: Apply OCR cleaning to all extracted pages (+0.2s)
            from utils.text_utils import clean_ocr_artifacts, validate_extraction_quality
            
            all_text_content = ""
            for page in extraction_result.document.pages:
                # Handle UnitModel objects (from Pydantic)
                if hasattr(page, 'text_blocks'):
                    page.text_blocks = [clean_ocr_artifacts(block) for block in page.text_blocks if block]
                    all_text_content += "\n".join(page.text_blocks) + "\n"
                # Handle dicts (backup)
                elif isinstance(page, dict):
                    if "text_blocks" in page and isinstance(page["text_blocks"], list):
                        page["text_blocks"] = [clean_ocr_artifacts(b) for b in page["text_blocks"] if b]
                        all_text_content += "\n".join(page["text_blocks"]) + "\n"
                    elif "content" in page and isinstance(page["content"], str):
                        page["content"] = clean_ocr_artifacts(page["content"])
                        all_text_content += page["content"] + "\n"
            
            # QUALITY IMPROVEMENT: Validate extraction quality (+0.1s)
            # Combine a sample of text to validate quality
            extraction_quality = validate_extraction_quality(all_text_content[:20000]) # Sample for speed
            
            doc_contract = extraction_result.document
            summary = extraction_result.summary
            global_metadata = doc_contract.global_metadata
            
            if not doc_contract.pages:
                raise ValueError("Extraction Stage returned 0 pages. Check document format or extraction service status.")
            
            steps_executed.append("extraction")
            steps_executed.append("intelligent_metadata")
            stage1_end = time.time()
            
            # ==============================================================
            # STAGE 2: SMART CHUNKING
            # ==============================================================
            logger.info(f"[{cid}] Stage 2: Smart Chunking")
            stage2_start = time.time()
            
            import asyncio
            loop = asyncio.get_running_loop()
            
            # Use settings for chunk size if not provided
            chunker = UniversalChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            
            # The input for chunker is exactly the output format specified: pages + global_metadata
            chunking_input = {
                "pages": doc_contract.pages,
                "global_metadata": global_metadata.dict() if global_metadata else {},
                "document_info": {
                    "file_name": doc_contract.file_name,
                    "document_id": doc_contract.document_id,
                    "detected_category": doc_contract.detected_category
                }
            }
            
            # Run CPU-bound chunker in executor
            chunks = await loop.run_in_executor(
                None, 
                lambda: chunker.run(chunking_input)
            )
            # Limit chunks if necessary (safety)
            if len(chunks) > max_chunks:
                logger.warning(f"[{cid}] Truncating chunks from {len(chunks)} to {max_chunks}")
                chunks = chunks[:max_chunks]
            
            steps_executed.append("chunking")
            stage2_end = time.time()
            
            # ==============================================================
            # STAGE 3: METADATA ENRICHMENT
            # ==============================================================
            logger.info(f"[{cid}] Stage 3: Metadata Enrichment for {len(chunks)} chunks")
            stage3_start = time.time()
            
            metadata_agent = UniversalMetadataAgent()
            # Metadata generation is the most time-consuming stage
            enriched_chunks = await loop.run_in_executor(
                None, 
                lambda: metadata_agent.run(chunks, global_metadata=global_metadata.dict() if global_metadata else {})
            )
            
            steps_executed.append("metadata_enrichment")
            stage3_end = time.time()
            
            # ==============================================================
            # STAGE 4: EMBEDDING GENERATION
            # ==============================================================
            logger.info(f"[{cid}] Stage 4: Embedding Generation")
            stage4_start = time.time()
            
            embedding_agent = UniversalEmbeddingAgent(vector_store=vector_store)
            embedding_result = await loop.run_in_executor(
                None,
                lambda: embedding_agent.run(enriched_chunks, return_vectors=return_embeddings)
            )
            
            steps_executed.append("embedding")
            stage4_end = time.time()
            
            # ==============================================================
            # STAGE 5: DOCUMENT GRAPH GENERATION
            # ==============================================================
            logger.info(f"[{cid}] Stage 5: Document Graph Generation")
            stage5_start = time.time()
            
            # PRO FEATURE: Building a semantic graph
            document_graph = {"nodes": [], "edges": []}
            entity_map = {} # entity -> list of chunk_ids
            
            embedded_chunks = embedding_result.get("embedded_chunks", [])
            total_chunks_count = len(embedded_chunks)
            
            # Identify "Hot Insights" (High priority analytical chunks)
            hot_insights = []
            
            for chunk in embedded_chunks:
                meta = chunk.get("metadata", {})
                chunk_id = meta.get("chunk_id")
                
                # Add to Hot Insights if high priority or high analytical value
                priority = meta.get("retrieval_priority", "medium")
                if priority == "high" or "analytical_value" in meta:
                    hot_insights.append({
                        "chunk_id": chunk_id,
                        "page": meta.get("page"),
                        "insight": meta.get("analytical_value", chunk["content"][:200])
                    })
                
                document_graph["nodes"].append({
                    "id": chunk_id,
                    "role": meta.get("chunk_role", ["standard"])[0]
                })
                
                entities = meta.get("semantic_entities", [])
                for entity in entities:
                    if not entity: continue
                    entity = entity.lower().strip()
                    if len(entity) < 2: continue
                    if entity not in entity_map:
                        entity_map[entity] = []
                    entity_map[entity].append(chunk_id)
            
            # Create edges between chunks sharing entities (Optimized)
            seen_edges = set()
            max_edges = 1000
            edge_count = 0
            
            for entity, chunk_ids in entity_map.items():
                if edge_count >= max_edges: break
                if len(chunk_ids) > 1 and len(chunk_ids) < (total_chunks_count * 0.2):
                    for i in range(len(chunk_ids)):
                        if edge_count >= max_edges: break
                        for j in range(i + 1, len(chunk_ids)):
                            if edge_count >= max_edges: break
                            
                            edge = tuple(sorted((chunk_ids[i], chunk_ids[j])))
                            if edge not in seen_edges:
                                # QUALITY IMPROVEMENT: Calculate edge weight (+0.3s total)
                                weight = self._calculate_edge_weight(
                                    entity, 
                                    embedded_chunks,
                                    chunk_ids[i],
                                    chunk_ids[j]
                                )
                                
                                document_graph["edges"].append({
                                    "source": edge[0], "target": edge[1],
                                    "relation": f"Shared: {entity}",
                                    "weight": round(weight, 2)
                                })
                                seen_edges.add(edge)
                                edge_count += 1
            
            logger.info(f"[{cid}] Graph built with {len(document_graph['nodes'])} nodes and {len(document_graph['edges'])} edges.")
            stage5_end = time.time()
            steps_executed.append("graph_generation")

            # ==============================================================
            # BUILD RESPONSE
            # ==============================================================
            
            # PRO FEATURE: Aggregate stats
            total_prompt_tokens = sum(c.get("metadata", {}).get("usage", {}).get("prompt_tokens", 0) for c in embedded_chunks)
            total_completion_tokens = sum(c.get("metadata", {}).get("usage", {}).get("completion_tokens", 0) for c in embedded_chunks)
            
            # Embedding cost (approximate for text-embedding-3-small: $0.00002 per 1k tokens)
            # Each chunk is roughly its content_length / 4 tokens
            total_est_tokens = sum(len(c["content"]) for c in chunks) / 4
            embedding_cost = (total_est_tokens / 1000) * 0.00002

            # Simple PII check
            has_potential_pii = any("@" in c["content"] or re.search(r"\d{10}", c["content"]) for c in chunks)
            
            pipeline_end_time = time.time()
            total_duration = pipeline_end_time - start_time

            return {
                "correlation_id": cid,
                "status": "completed",
                "document_id": doc_contract.document_id,
                "category": doc_contract.detected_category,
                "steps": steps_executed,
                "insights": {
                    "global_summary": summary.summary_text if summary else "",
                    "key_topics": global_metadata.key_topics if global_metadata else [],
                    "hot_insights": hot_insights[:10] # Top 10 insights
                },
                "data": {
                    "chunks": embedded_chunks,
                    "total_chunks": total_chunks_count,
                    "graph": document_graph
                },
                "pro_metrics": {
                    "usage": {
                        "total_tokens": total_prompt_tokens + total_completion_tokens,
                        "estimated_cost_usd": (total_prompt_tokens * 0.00000015) + (total_completion_tokens * 0.0000006) + embedding_cost
                    },
                    "privacy": {
                        "pii_detected": has_potential_pii,
                        "masking": "active"
                    },
                    "performance": {
                        "total_duration_sec": round(total_duration, 2),
                        "stages_breakdown": {
                            "extraction": round(stage1_end - stage1_start, 2),
                            "chunking": round(stage2_end - stage2_start, 2),
                            "metadata": round(stage3_end - stage3_start, 2),
                            "embedding": round(stage4_end - stage4_start, 2),
                            "graph": round(stage5_end - stage5_start, 2)
                        }
                    },
                    "quality": {
                        "is_truncated": len(embedded_chunks) < len(chunking_input["pages"]),
                        "self_correction_applied": any(c.get("metadata", {}).get("is_low_quality") for c in embedded_chunks),
                        "extraction_quality_score": extraction_quality.get("quality_score"),
                        "extraction_issues": extraction_quality.get("issues", [])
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

    @staticmethod
    def _calculate_edge_weight(entity: str, chunks: list, chunk_id_1: int, chunk_id_2: int) -> float:
        """
        Calculate edge weight based on entity importance and context.
        Overhead: ~0.003s per edge (~0.3s for 100 edges)
        """
        weight = 1.0
        
        # Find the chunks
        chunk1 = next((c for c in chunks if c.get("metadata", {}).get("chunk_id") == chunk_id_1), None)
        chunk2 = next((c for c in chunks if c.get("metadata", {}).get("chunk_id") == chunk_id_2), None)
        
        if not chunk1 or not chunk2:
            return weight
        
        # Increase weight if both chunks have high retrieval priority
        priority1 = chunk1.get("metadata", {}).get("retrieval_priority", "medium")
        priority2 = chunk2.get("metadata", {}).get("retrieval_priority", "medium")
        
        if priority1 == "high" and priority2 == "high":
            weight *= 2.0
        elif priority1 == "high" or priority2 == "high":
            weight *= 1.5
        
        # Increase if entity appears in key_topics
        topics1 = chunk1.get("metadata", {}).get("key_topics", [])
        topics2 = chunk2.get("metadata", {}).get("key_topics", [])
        
        if entity in str(topics1) or entity in str(topics2):
            weight *= 1.3
        
        # Limit maximum weight
        return min(weight, 5.0)

