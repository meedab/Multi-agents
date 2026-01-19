from fastapi import APIRouter, HTTPException
from models.schemas import EmbeddingItem, BaseAgentResponse
from utils.agent_base import AgentBase
from typing import List, Dict, Any, Optional
import sqlite3
import os
import json
import uuid

router = APIRouter()

# Try to import supabase
try:
    from supabase import create_client
except Exception:
    create_client = None

class EmbeddingStoreAgent(AgentBase):
    def __init__(self):
        super().__init__(name="EmbeddingStoreAgent", version="1.1.0")
        self.db_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vector_store.db"))
        
        # Try to import litellm
        try:
            from litellm import embedding
            self.embedding_fn = embedding
            self.has_real_embeddings = True
        except ImportError:
            self.has_real_embeddings = False

    def _ensure_db(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(
            "CREATE TABLE IF NOT EXISTS embeddings (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT, metadata TEXT, vector BLOB)"
        )
        conn.commit()
        conn.close()

    def _get_embedding(self, text: str) -> List[float]:
        if self.has_real_embeddings:
            try:
                response = self.embedding_fn(model="text-embedding-3-small", input=[text])
                return response.data[0]['embedding']
            except Exception:
                pass
        
        # Fallback to deterministic vector
        import hashlib
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        dim = 1536
        vec = []
        for i in range(dim):
            b = digest[i % len(digest)]
            v = (b / 255.0) * 2.0 - 1.0
            vec.append(v)
        norm = (sum(x * x for x in vec) ** 0.5) or 1.0
        return [x / norm for x in vec]

    def _insert_supabase(self, items_payload: List[Dict[str, Any]]) -> Dict[str, int]:
        supabase_url = os.environ.get("SUPABASE_URL")
        supabase_key = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_ANON_KEY")
        if not supabase_url or not supabase_key or create_client is None:
            return {"inserted": 0, "failed": len(items_payload)}

        try:
            supa = create_client(supabase_url, supabase_key)
            resp = supa.table("embeddings").insert(items_payload).execute()
            if hasattr(resp, "data") and resp.data:
                return {"inserted": len(resp.data), "failed": len(items_payload) - len(resp.data)}
            return {"inserted": 0, "failed": len(items_payload)}
        except Exception:
            return {"inserted": 0, "failed": len(items_payload)}

    def store(self, items: List[EmbeddingItem], correlation_id: Optional[str] = None) -> Dict[str, Any]:
        items_payload = []
        for it in items:
            vec = self._get_embedding(it.content)
            items_payload.append({
                "content": it.content,
                "metadata": json.dumps(it.metadata),
                "vector": vec,
            })

        # Try Supabase first
        supa_result = self._insert_supabase(items_payload)
        if supa_result["inserted"] > 0:
            return {**supa_result, "embedding_method": "litellm" if self.has_real_embeddings else "deterministic"}

        # Local sqlite storage fallback
        self._ensure_db()
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        inserted, failed = 0, 0
        for p in items_payload:
            try:
                cur.execute(
                    "INSERT INTO embeddings (content, metadata, vector) VALUES (?, ?, ?)",
                    (p["content"], p["metadata"], json.dumps(p["vector"]))
                )
                inserted += 1
            except Exception:
                failed += 1
        conn.commit()
        conn.close()
        
        return {
            "inserted": inserted, 
            "failed": failed,
            "embedding_method": "litellm" if self.has_real_embeddings else "deterministic",
            "total_processed": len(items)
        }

agent = EmbeddingStoreAgent()

@router.post("/agents/embedding-store")
async def embedding_store(items: List[EmbeddingItem]):
    correlation_id = str(uuid.uuid4())
    try:
        result = agent.store(items, correlation_id=correlation_id)
        return agent.create_response(data=result, correlation_id=correlation_id)
    except Exception as e:
        agent.log_error("Embedding storage failed", e, correlation_id)
        return agent.create_response(
            data={"inserted": 0, "failed": len(items)}, 
            correlation_id=correlation_id,
            status="error",
            error={"message": str(e), "code": "EMBEDDING_ERR"}
        )
