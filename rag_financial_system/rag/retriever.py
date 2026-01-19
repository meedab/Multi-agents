from typing import List, Dict, Any, Optional
import logging
import asyncio
import time
from config import settings
from supabase import create_client
from rag_utils.embedding_utils import get_embeddings
from rag_utils.performance import should_skip_reranking

class RAGRetriever:
    def __init__(self):
        self.supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        self.model = settings.EMBEDDING_MODEL
        self.api_key = settings.LITELLM_API_KEY or settings.OPENAI_API_KEY
        self.api_base = settings.LITELLM_API_BASE
        
        # PROPOSED IMPROVEMENT: AI Reranker (Cross-Encoder)
        # RERANKER TEMPORAIREMENT DÉSACTIVÉ pour accélérer le démarrage
        # Le reranker sera réactivé une fois le problème pyparsing résolu
        self.reranker = None
        logging.info("Reranker Cross-Encoder DISABLED (temporary fix for startup issues).")
        
    def get_document_id(self, company_name: str, fiscal_year: str) -> int:
        """Resolve document_id from company and year."""
        try:
            res = self.supabase.table("documents_catalog")\
                .select("id")\
                .ilike("company_name", company_name)\
                .eq("fiscal_year", fiscal_year)\
                .limit(1)\
                .execute()
            if res.data:
                return res.data[0]['id']
            return None
        except Exception as e:
            logging.error(f"Failed to resolve document_id: {e}")
            return None

    async def retrieve(self, question: str, top_k: int = 5, threshold: float = 0.2, filter_metadata: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Retrieve relevant chunks using HYBRID SEARCH (Vector + Keyword) with STRICT DOCUMENT ISOLATION."""
        try:
            loop = asyncio.get_event_loop()
            # --- STRICT ENFORCEMENT OF DOCUMENT ID ---
            filter_metadata = filter_metadata or {}
            
            # 1. Check for document_id
            doc_id = filter_metadata.get("document_id")
            if not doc_id:
                # 2. Try to resolve if missing but context provided
                if filter_metadata.get("company_name") and filter_metadata.get("fiscal_year"):
                    doc_id = self.get_document_id(filter_metadata["company_name"], filter_metadata["fiscal_year"])
                    if doc_id:
                        filter_metadata["document_id"] = doc_id
                        logging.info(f"Resolved document_id: {doc_id}")
            
            # 3. IF STILL MISSING -> STOP
            if not filter_metadata.get("document_id"):
                raise ValueError("CRITICAL SECURITY: 'document_id' is REQUIRED for retrieval. Global search is disabled.")
            
            required_doc_id = filter_metadata["document_id"]
            
            # --- FILTER OPTIMIZATION ---
            # To avoid case-sensitivity issues with company names (e.g. ONCF vs oncf) in JSONB,
            # we strip 'company_name' and 'fiscal_year' from the RPC filter since 'document_id' 
            # provides sufficient and strict isolation.
            rpc_filter = {"document_id": required_doc_id}
            if "source_type" in filter_metadata:
                rpc_filter["source_type"] = filter_metadata["source_type"]
            
            # Enforce constraints
            top_k = min(top_k, 5)
            
            # Use heuristics for numeric check
            import re
            is_numeric = bool(re.search(r'\d', question)) or any(kw in question.lower() for kw in ["chiffre", "montant", "dette", "résultat", "table", "tableau"])
            
            search_k = 20 if is_numeric else 10
            
            # Generate embedding for question with Smart Fallback (Async)
            from rag_utils.embedding_utils import get_embeddings_async
            embeddings = await get_embeddings_async([question], self.model, self.api_key, self.api_base)
            embedding = embeddings[0]
            
            # Call HYBRID RPC function
            # NOTE: We ensure filter_metadata contains document_id, so RPC will respect it.
            rpc_params = {
                "query_text": str(question),
                "query_embedding": embedding,
                "match_count": 15,
                "filter_metadata": rpc_filter,
                "full_text_weight": float(1.2 if not is_numeric else 0.8),
                "vector_weight": float(1.0)
            }
            
            logging.info(f"Calling hybrid_match with params: { {k: v for k, v in rpc_params.items() if k != 'query_embedding'} }")
            
            try:
                rpc_response = self.supabase.rpc("hybrid_match_financial_documents", rpc_params).execute()
                matches = rpc_response.data or []
                logging.info(f"Hybrid RPC returned {len(matches)} matches")
            except Exception as rpc_err:
                logging.warning(f"Hybrid RPC failed: {rpc_err}. Falling back to standard vector match.")
                # FALLBACK: Standard Vector Match
                fallback_params = {
                    "query_embedding": embedding,
                    "match_threshold": 0.3,
                    "match_count": 15,
                    "filter_metadata": rpc_filter
                }
                try:
                    # Lower threshold to be more inclusive
                    fallback_params["match_threshold"] = 0.01 
                    logging.info(f"Calling fallback match with params: { {k: v for k, v in fallback_params.items() if k != 'query_embedding'} }")
                    rpc_response = self.supabase.rpc("match_financial_documents", fallback_params).execute()
                    matches = rpc_response.data or []
                    logging.info(f"Fallback Vector RPC returned {len(matches)} matches")
                except Exception as fallback_err:
                    logging.error(f"Fallback match also failed: {fallback_err}")
                    matches = []

                # Final Fallback: Pure Keyword Search via standard filters
                if not matches:
                    logging.info("Both Vector RPCs failed or returned nothing. Trying basic text search...")
                    try:
                        # Standard Supabase filter: .text_search('column', 'query')
                        # We must apply document_isolation via metadata filter
                        # Using ilike as a last resort if text_search is tricky
                        kw_res = self.supabase.table("financial_documents")\
                            .select("id, content, metadata")\
                            .ilike("content", f"%{question[:20]}%")\
                            .contains("metadata", {"document_id": required_doc_id})\
                            .limit(top_k).execute()
                        
                        matches = kw_res.data or []
                        logging.info(f"Basic filter search returned {len(matches)} matches")
                    except Exception as kw_err:
                        logging.error(f"Basic filter search failed: {kw_err}")
                        matches = []
                
                # Assign dummy similarity if keyword matched
                for m in matches:
                    if 'similarity' not in m: m['similarity'] = 0.5
            # Ensure metadata is formatted
            import json
            for m in matches:
                if isinstance(m.get('metadata'), str):
                    m['metadata'] = json.loads(m['metadata'])
            
            # --- DEFENSE IN DEPTH: POST-FILTERING ---
            # Explicitly remove any chunk that doesn't match the ID (in case RPC filter failed silently)
            initial_count = len(matches)
            matches = [
                m for m in matches 
                if str(m.get('metadata', {}).get('document_id')) == str(required_doc_id)
            ]
            if len(matches) < initial_count:
                logging.warning(f"SECURITY ALERT post-filter: Removed {initial_count - len(matches)} chunks from wrong documents! Remaining: {len(matches)}")
            else:
                logging.info(f"Post-filter check passed: {len(matches)} chunks match document_id {required_doc_id}")

            # --- RERANKING LOGIC (Async-friendly with smart skipping) ---
            similarity_scores = [m.get('similarity', 0) for m in matches]
            
            # KEY OPTIMIZATION: Skip reranking for certain query types
            if self.reranker and matches and not should_skip_reranking(question, similarity_scores):
                rerank_start = time.time()
                logging.info(f"Reranking {len(matches)} results...")
                query_item_pairs = [[question, m['content']] for m in matches]
                
                # Run CPU-bound reranking in a thread to keep event loop responsive
                scores = await loop.run_in_executor(None, lambda: self.reranker.predict(query_item_pairs))
                
                for i, score in enumerate(scores):
                    matches[i]['rerank_score'] = float(score)
                matches.sort(key=lambda x: x['rerank_score'], reverse=True)
                rerank_time = time.time() - rerank_start
                logging.info(f"Reranking completed in {rerank_time*1000:.0f}ms")
            else:
                if self.reranker:
                    logging.info("Skipping reranking - heuristic suggests it's unnecessary")
            
            # Final top_k selection
            if is_numeric:
                ocr_matches = [m for m in matches if m.get('metadata', {}).get('source_type') == 'ocr_table']
                text_matches = [m for m in matches if m.get('metadata', {}).get('source_type') != 'ocr_table']
                matches = (ocr_matches + text_matches)[:top_k]
            else:
                matches = matches[:top_k]
            
            return matches
            
        except ValueError as ve:
             # Pass through critical security errors
             raise ve
        except Exception as e:
            logging.error(f"Hybrid Retrieval failed: {e}")
            return []
