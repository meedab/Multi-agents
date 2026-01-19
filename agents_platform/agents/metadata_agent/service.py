from fastapi import APIRouter
from models.schemas import MetadataRequest, BaseAgentResponse, AgentInfo
from utils.agent_base import AgentBase
from typing import Dict, Any, List, Optional
import re
import uuid

router = APIRouter()

class MetadataIntelligenceAgent(AgentBase):
    def __init__(self):
        super().__init__(name="MetadataIntelligenceAgent", version="1.2.0")
        self.quality_gate_enabled = True
        # Try importing langdetect
        try:
            from langdetect import detect
            self.detect_lang = detect
        except ImportError:
            self.detect_lang = lambda x: "unknown"

    def _redact_pii(self, text: str) -> str:
        """Simple regex-based PII redaction."""
        # Emails
        text = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', '[EMAIL_REDACTED]', text)
        # Phone numbers (loose)
        text = re.sub(r'\b(?:\+?\d{1,3}[- ]?)?\(?\d{3}\)?[- ]?\d{3}[- ]?\d{4}\b', '[PHONE_REDACTED]', text)
        return text

    def _extract_entities(self, text: str):
        # deterministic simple entity extraction: numbers and ALLCAPS phrases
        nums = re.findall(r"\b\d+[\d,\.]*\b", text)
        caps = re.findall(r"\b[A-Z]{2,}\b", text)
        return {"numbers": List(set(nums)), "caps": List(set(caps))}

    def validate_metadata(self, metadata: Dict[str, Any]) -> bool:
        """
        Quality Gate Validation Rules.
        """
        required_fields = ["document_id", "chunk_id", "category", "content_type"]
        for field in required_fields:
            if field not in metadata or metadata[field] is None:
                return False
        
        # Check if it's empty or too generic
        if not metadata.get("tags") and not metadata.get("entities", {}).get("numbers"):
             # For some documents this might be okay, but we want contextual metadata
             pass
             
        return True

    def apply_fallback(self, req: MetadataRequest) -> Dict[str, Any]:
        """
        Deterministic fallback metadata.
        """
        return {
            "document_id": req.document_id or "unknown",
            "chunk_id": req.chunk_id,
            "category": req.category or "generic_document",
            "content_type": "text",
            "metadata_quality": "fallback",
            "tags": ["autoparsed"],
            "entities": {"numbers": [], "caps": []},
            "summary": req.content[:100] if req.content else ""
        }

    def process_metadata(self, req: MetadataRequest, correlation_id: Optional[str] = None) -> Dict[str, Any]:
        content = req.content or ""
        
        # Initial extraction
        metadata: Dict[str, Any] = {
            "document_id": req.document_id or str(uuid.uuid4()),
            "chunk_id": req.chunk_id,
            "unit_id": req.unit_id,
            "source_type": req.source_type,
            "category": req.category or "generic_document",
            "content_type": "table" if "table" in content.lower() else "text",
            "length": len(content),
            "metadata_quality": "high"
        }
        
        # tags
        tags = []
        if len(content) > 1000:
            tags.append("long")
        if any(c.isdigit() for c in content):
            tags.append("numeric")
        if "table" in content.lower():
            tags.extend(["table_data", "structured"])
        
        
        # PII Check
        content_redacted = self._redact_pii(content)
        if content_redacted != content:
             tags.append("pii_redacted")

        metadata["tags"] = tags
        
        # Language Detection (on first 500 chars)
        try:
             lang = self.detect_lang(content[:500])
             metadata["language"] = lang
        except Exception:
             metadata["language"] = "unknown"

        # Simplified entity extraction (heuristic)
        nums = re.findall(r"\b\d+[\d,\.]*\b", content)
        caps = re.findall(r"\b[A-Z]{2,}\b", content)
        metadata["entities"] = {"numbers": list(set(nums))[:10], "caps": list(set(caps))[:10]}
        
        metadata["summary"] = content[:300].strip()

        # Quality Gate
        if self.quality_gate_enabled and not self.validate_metadata(metadata):
            self.logger.warning(f"Metadata validation failed for chunk {req.chunk_id}. Applying fallback.")
            return self.apply_fallback(req)

        return metadata

agent = MetadataIntelligenceAgent()

@router.post("/agents/metadata-intelligence")
async def metadata_intelligence(req: MetadataRequest):
    correlation_id = str(uuid.uuid4())
    try:
        result = agent.process_metadata(req, correlation_id=correlation_id)
        return agent.create_response(data={"metadata": result}, correlation_id=correlation_id)
    except Exception as e:
        agent.log_error("Metadata processing failed", e, correlation_id)
        return agent.create_response(
            data={"metadata": agent.apply_fallback(req)}, 
            correlation_id=correlation_id,
            status="partial_success",
            error={"message": str(e), "code": "METADATA_ERR"}
        )
