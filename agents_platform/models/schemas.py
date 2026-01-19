from typing import List, Optional, Any, Dict
from pydantic import BaseModel, Field
import uuid

# --- SHARED CONTRACT ---

class ImageModel(BaseModel):
    image_path: str
    image_type: str  # chart | table | scan | image
    page: Optional[int] = None
    upload_status: Optional[str] = None

class TableModel(BaseModel):
    table_name: Optional[str] = "Untitled"
    rows: List[Dict[str, Any]]
    page: Optional[int] = None

class UnitModel(BaseModel):
    unit_id: str
    unit_type: str  # page | sheet | slide
    title: Optional[str] = None
    text_blocks: List[str] = []
    tables: List[TableModel] = []
    images: List[ImageModel] = []

class GlobalMetadata(BaseModel):
    document_id: str
    page_count: int
    detected_category: Optional[str] = None
    language: List[str] = []
    tables_count: int = 0
    images_count: int = 0
    contains_scanned_pages: bool = False
    contains_tables: bool = False
    contains_charts: bool = False
    extraction_duration_seconds: float = 0.0
    ocr_confidence_estimate: Optional[float] = None
    metadata_quality: str = "auto"
    
    # Intelligent Metadata (LLM-Enhanced)
    key_topics: Optional[List[str]] = None
    entities: Optional[Dict[str, List[str]]] = None  # {"persons": [...], "organizations": [...], "locations": [...]}
    sentiment: Optional[str] = None  # "positive", "neutral", "negative"
    document_type_refined: Optional[str] = None  # More specific than detected_category
    confidence_score: Optional[float] = None  # 0.0 to 1.0

class DocumentSummary(BaseModel):
    summary_text: str
    highlights: List[str]
    recommended_actions: List[str]
    model_used: str

class ProcessingStats(BaseModel):
    duration_seconds: float
    pages_processed: int
    tables_extracted: int
    images_extracted: int

class DocumentContract(BaseModel):
    schema_version: str = "1.0"
    document_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    file_name: str
    file_type: str
    file_extension: str
    detected_category: str
    language: List[str] = ["fr"]
    pages: List[UnitModel] = []
    global_metadata: Optional[GlobalMetadata] = None
    
    # Backward compatibility
    @property
    def units(self) -> List[UnitModel]:
        return self.pages
    
    @units.setter
    def units(self, value: List[UnitModel]):
        self.pages = value

# --- AGENT WRAPPERS ---

class AgentInfo(BaseModel):
    agent_name: str
    agent_version: str
    correlation_id: Optional[str] = None

class BaseAgentResponse(BaseModel):
    agent_info: AgentInfo
    status: str = "success"
    error: Optional[Dict[str, Any]] = None

# --- LEGACY MODELS (KEEP FOR COMPATIBILITY) ---

class DocumentModel(BaseModel):
    document_id: str
    source_type: str
    units: List[UnitModel]

class DocExtractorRequest(BaseModel):
    file_path: Optional[str] = None
    company_id: Optional[str] = None
    fiscal_year: Optional[str] = None

class MetadataRequest(BaseModel):
    chunk_id: int
    content: str
    unit_id: str
    source_type: str
    document_id: Optional[str] = None
    category: Optional[str] = None

class EmbeddingItem(BaseModel):
    content: str
    metadata: Dict[str, Any]

class InsightRequest(BaseModel):
    question: str
    retrieved_chunks: List[Dict[str, Any]]

class PipelineRequest(BaseModel):
    file_path: str
    company_id: Optional[str] = None
    fiscal_year: Optional[str] = None

class ExtendedAgentResponse(BaseModel):
    agent_name: str
    agent_version: str
    correlation_id: str
    document: DocumentContract
    summary: Optional[DocumentSummary] = None
    processing_stats: Optional[ProcessingStats] = None
