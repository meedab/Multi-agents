from typing import List, Dict
import litellm
from config import settings
import time


class EmbeddingGenerator:
    def __init__(self):
        self.api_key = settings.LITELLM_API_KEY or settings.OPENAI_API_KEY
        self.api_base = settings.LITELLM_API_BASE
        self.model = settings.EMBEDDING_MODEL
        self.batch_size = 100
        self.max_retries = 3
    
    def generate_embeddings(self, chunks: List[Dict[str, any]]) -> List[Dict[str, any]]:
        """Generate embeddings for all chunks with batching."""
        chunks_with_embeddings = []
        
        for i in range(0, len(chunks), self.batch_size):
            batch = chunks[i:i + self.batch_size]
            
            texts = [chunk['content'] for chunk in batch]
            
            embeddings = self._embed_batch(texts)
            
            for chunk, embedding in zip(batch, embeddings):
                chunk['embedding'] = embedding
                chunks_with_embeddings.append(chunk)
        
        return chunks_with_embeddings
    
    def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of texts with retry logic."""
        for attempt in range(self.max_retries):
            try:
                response = litellm.embedding(
                    input=texts,
                    model=self.model,
                    api_key=self.api_key,
                    api_base=self.api_base
                )
                
                embeddings = []
                for item in response.data:
                    if isinstance(item, dict):
                        embeddings.append(item['embedding'])
                    else:
                        embeddings.append(item.embedding)
                return embeddings
            
            except Exception as e:
                if attempt == self.max_retries - 1:
                    raise e
                
                wait_time = 2 ** attempt
                time.sleep(wait_time)
        
        return []
    
    def embed_query(self, query: str) -> List[float]:
        """Generate embedding for a single query."""
        try:
            response = litellm.embedding(
                input=[query],
                model=self.model,
                api_key=self.api_key,
                api_base=self.api_base
            )
            item = response.data[0]
            if isinstance(item, dict):
                return item['embedding']
            else:
                return item.embedding
        except Exception as e:
            raise Exception(f"Query embedding failed: {e}")
