from fastapi import FastAPI
import uvicorn
import logging

logging.basicConfig(level=logging.INFO)

print("Pre-import")
from agents.agent_document import DocumentAnalyzerAgent
print("Agent 1 imported")
from agents.agent_metadata import MetadataIntelligenceAgent
print("Agent 2 imported")
from agents.agent_embedding import EmbeddingAgent
print("Agent 3 imported")
from rag.qa_pipeline import QAPipeline
print("QA Pipeline imported")

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8002)
