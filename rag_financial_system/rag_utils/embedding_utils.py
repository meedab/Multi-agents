import logging
import litellm
import numpy as np
import os
from typing import List
from config import settings

_LOCAL_MODEL = None

def get_embeddings(texts: List[str], model: str, api_key: str, api_base: str) -> List[List[float]]:
    """
    Get embeddings with an automatic local fallback (all-MiniLM-L6-v2) if API fails.
    """
    try:
        response = litellm.embedding(
            model=model,
            input=texts,
            api_key=api_key,
            api_base=api_base,
            num_retries=0, # No retries
            timeout=5.0    # 5 seconds max wait
        )
        return [item['embedding'] if isinstance(item, dict) else item.embedding for item in response.data]
    except Exception as e:
        logging.warning(f"⚠️ CLOUD EMBEDDING FAILED. SHIFTING TO LOCAL FALLBACK IMMEDIATELY: {e}")
        return _get_local_fallback(texts)

async def get_embeddings_async(texts: List[str], model: str, api_key: str, api_base: str) -> List[List[float]]:
    """
    Async version of get_embeddings using aembedding.
    """
    try:
        response = await litellm.aembedding(
            model=model,
            input=texts,
            api_key=api_key,
            api_base=api_base,
            num_retries=0,
            timeout=5.0
        )
        return [item['embedding'] if isinstance(item, dict) else item.embedding for item in response.data]
    except Exception as e:
        logging.warning(f"⚠️ ASYNC CLOUD EMBEDDING FAILED: {e}")
        return _get_local_fallback(texts)

def _get_local_fallback(texts: List[str]) -> List[List[float]]:
    global _LOCAL_MODEL
    try:
        from sentence_transformers import SentenceTransformer
        if _LOCAL_MODEL is None:
            logging.info("⏳ Loading local embedding model (all-MiniLM-L6-v2)...")
            _LOCAL_MODEL = SentenceTransformer('all-MiniLM-L6-v2')
        
        local_embs = _LOCAL_MODEL.encode(texts)
        
        padded_embs = []
        target_dim = 1536
        for emb in local_embs:
            if len(emb) < target_dim:
                padded = np.pad(emb, (0, target_dim - len(emb)), 'constant').tolist()
                padded_embs.append(padded)
            else:
                padded_embs.append(emb[:target_dim].tolist())
        return padded_embs
    except Exception as local_e:
        logging.error(f"❌ Critical Failure: Local fallback also failed: {local_e}")
        return []
