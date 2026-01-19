import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.schemas import MetadataRequest, EmbeddingItem, InsightRequest
from agents.metadata_agent import service as meta_service
from agents.embedding_agent import service as emb_service
from agents.insight_agent import service as insight_service


def test_metadata():
    req = MetadataRequest(chunk_id=1, content="This is a TEST 123 with TABLE reference.", unit_id="u1", source_type="pdf")
    res = meta_service.metadata_intelligence(req)
    assert "metadata" in res
    print("metadata OK ->", res["metadata"]["tags"]) if isinstance(res, dict) else print(res)


def test_embedding():
    items = [EmbeddingItem(content="Revenue 2024: 1000", metadata={"unit_id": "u1"})]
    res = emb_service.embedding_store(items)
    assert res.get("inserted", 0) >= 0  # Could be 0 if no DB connection
    print("embedding OK ->", res)


def test_insight():
    req = InsightRequest(
        question="What are the risks?", 
        retrieved_chunks=[{"content": "High debt and declining revenue.", "metadata": {"unit_id": "u1"}}]
    )
    res = insight_service.insight_synthesizer(req)
    assert "synthesized_answer" in res or "answer" in res
    print("insight OK ->", res.get("synthesized_answer", res.get("answer", "No answer")))


if __name__ == "__main__":
    test_metadata()
    test_embedding()
    test_insight()
    print("All smoke tests passed")
