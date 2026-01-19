
import logging
import litellm
import time
from typing import Dict, Any, List
from supabase import create_client
from config import settings
from rag_utils.validators import validate_agent3_output

class EmbeddingAgent:
    def __init__(self):
        self.name = "Agent 3 - Embedding & Store"
        self.supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        self.model = settings.EMBEDDING_MODEL
        self.api_key = settings.LITELLM_API_KEY or settings.OPENAI_API_KEY
        self.api_base = settings.LITELLM_API_BASE
        
    def run(self, chunks: List[Dict[str, Any]], progress_callback=None) -> Dict[str, Any]:
        logging.info(f"Starting {self.name}...")
        
        # INCREASED BATCH SIZE: Processing 100 chunks at once to minimize network calls
        batch_size = 100 
        
        inserted_count = 0
        failed_count = 0
        errors = []
        
        total_batches = (len(chunks) + batch_size - 1) // batch_size
        
        for i in range(0, len(chunks), batch_size):
            batch_num = (i // batch_size) + 1
            if progress_callback:
                # Progress from 80% to 98% during embedding
                sub_progress = 80 + int((batch_num / total_batches) * 18)
                progress_callback(sub_progress, f"Embedding batch {batch_num}/{total_batches}")
                
            batch = chunks[i:i + batch_size]
            texts = [c["content"] for c in batch]
            
            try:
                # Generate Embeddings
                # "Can call Agents Platform /agents/embedding-store for deterministic vectors"
                try:
                    from agents_client import embedding_store
                    # If this succeeds, we get standard vectors. 
                    # But wait, the embedding_store endpoint ALSO PERSISTS to its own DB.
                    # The doc says "Agent 3 Logic ... Performs batch upsert to Supabase".
                    # And "Agents Platform ... Generate vectors & persist to DB".
                    # So if we call remote, it persists. If we do local, we persist.
                    # I will stick to the LOCAL ADAPTIVE logic as primary RAG implementation, 
                    # matching Section 4 description: "Calls utils/embedding_utils.py ... Batch upsert to Supabase".
                    pass
                except ImportError:
                    pass
                
                from rag_utils.embedding_utils import get_embeddings
                embeddings = get_embeddings(texts, self.model, self.api_key, self.api_base)
                
                # Prepare Upsert Data
                data_to_insert = []
                for j, doc in enumerate(batch):
                    data_to_insert.append({
                        "content": doc["content"],
                        "metadata": doc["metadata"],
                        "embedding": embeddings[j]
                    })
                
                # Insert to Supabase
                res = self.supabase.table("financial_documents").insert(data_to_insert).execute()
                inserted_count += len(res.data)
                
            except Exception as e:
                logging.error(f"Batch Insert Failed: {e}")
                failed_count += len(batch)
                errors.append(str(e))
                
        result = {
            "inserted": inserted_count,
            "failed": failed_count,
            "errors": errors
        }
        
        # Self Check
        if not validate_agent3_output(result):
             raise RuntimeError("Agent 3 Output Validation Failed")

        logging.info(f"{self.name} Finished. Inserted: {inserted_count}, Failed: {failed_count}")
        return result
