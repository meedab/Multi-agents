# 🤖 Agents Platform - Complete Technical Documentation

A modular, stateless, multi-format document processing platform exposing four independent intelligent agents as HTTP microservices. Each agent is designed to be called independently or as part of an integrated pipeline.

---

## 📋 Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Installation & Setup](#installation--setup)
4. [Agent Endpoints](#agent-endpoints)
5. [Data Models](#data-models)
6. [Integration with RAG System](#integration-with-rag-system)
7. [Configuration & Environment](#configuration--environment)

---

## 🌟 Overview

The **Agents Platform** decouples document processing from business logic by exposing four independent HTTP endpoints:

| Agent | Purpose | Input | Output |
|-------|---------|-------|--------|
| **Document Extractor** | Parse & normalize multi-format documents | File (multipart/JSON path) | Normalized `DocumentModel` |
| **Metadata Intelligence** | Extract & classify metadata from content | Text chunk + metadata | Classification, sentiment, entities |
| **Embedding Store** | Generate deterministic vectors & persist | Content + metadata | Vector ID + persistence status |
| **Insight Synthesizer** | Cross-reference chunks for synthesis | Question + retrieved chunks | Synthesized answer with analysis |

### **Key Design Principles**
- **Stateless**: Each agent is purely functional—no state persistence within the service.
- **Format-Agnostic**: Supports PDF, Excel, Word, PowerPoint via a unified loader interface.
- **Deterministic**: Embeddings are reproducible (same input → same vector always).
- **Fallback-Friendly**: Local SQLite for embeddings if Supabase unavailable; graceful degradation.

---

## 🏗️ Architecture

```
agents_platform/
├── app.py                          # FastAPI main app, router registration
├── models/
│   └── schemas.py                  # Pydantic models (DocumentModel, requests, responses)
├── utils/
│   └── router.py                   # File type detection (detect_source_type)
├── agents/
│   ├── document_extractor/
│   │   ├── pdf_loader.py           # PyMuPDF + Tesseract for PDFs
│   │   ├── excel_loader.py         # openpyxl, pandas for Excel
│   │   ├── word_loader.py          # python-docx for Word
│   │   ├── ppt_loader.py           # python-pptx for PowerPoint
│   │   └── service.py              # POST /agents/document-extractor
│   ├── metadata_agent/
│   │   └── service.py              # POST /agents/metadata-intelligence
│   ├── embedding_agent/
│   │   └── service.py              # POST /agents/embedding-store
│   └── insight_agent/
│       └── service.py              # POST /agents/insight-synthesizer
├── temp_uploads_agents/            # Temporary storage for multipart uploads
├── requirements.txt
├── README.md
└── DOCUMENTATION.md               # This file
```

### **Data Flow**

```
User File
    ↓
[Document Extractor] → Normalized DocumentModel
    ↓
[Metadata Intelligence] ← Process each chunk
    ↓
[Embedding Store] ← Store vectors + metadata
    ↓
[Insight Synthesizer] ← Generate insights from chunks
    ↓
Response
```

---

## 🚀 Installation & Setup

### **Prerequisites**
- Python 3.11+
- Tesseract OCR (for PDF image extraction)
  - Windows: [Download installer](https://github.com/UB-Mannheim/tesseract/wiki)
  - Linux: `sudo apt-get install tesseract-ocr`
  - macOS: `brew install tesseract`

### **Installation**

```bash
# Clone or navigate to agents_platform directory
cd agents_platform

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### **Running the Server**

```bash
# Development (with auto-reload):
python -m uvicorn app:app --port 8000 --reload

# Production:
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 4
```

Check health:
```bash
curl http://localhost:8000/agents/metadata-intelligence -X POST \
  -H "Content-Type: application/json" \
  -d '{"chunk_id": 1, "content": "Test", "unit_id": "123", "source_type": "pdf"}'
```

---

## 🛣️ Agent Endpoints

### **1. Document Extractor**

**Endpoint**: `POST /agents/document-extractor`

**Purpose**: Parse a document file (PDF, Excel, Word, PPT) and return a normalized `DocumentModel`.

#### **Request Format (Multipart Upload)**

When the file is accessible locally on the client:

```bash
curl -X POST http://localhost:8000/agents/document-extractor \
  -F "file=@/path/to/financial_report.xlsx"
```

**multipart/form-data**:
- `file`: Binary file content (required)
- `company_id`: Optional company identifier
- `fiscal_year`: Optional fiscal year (YYYY)

#### **Request Format (JSON with File Path)**

If the file is already on the agents platform server:

```bash
curl -X POST http://localhost:8000/agents/document-extractor \
  -H "Content-Type: application/json" \
  -d '{
    "file_path": "/path/to/document.pdf",
    "company_id": "ACME",
    "fiscal_year": "2024"
  }'
```

#### **Response Schema**

```json
{
  "document_id": "doc-uuid-123",
  "source_type": "excel",
  "units": [
    {
      "unit_id": "unit-001",
      "unit_type": "sheet",
      "title": "Financial Data",
      "text_blocks": [
        "Acme Corp reported revenue of $100M...",
        "Gross profit margin was 35%..."
      ],
      "tables": [
        {
          "table_name": "Income Statement",
          "rows": [
            {"year": "2024", "revenue": "100000000", "profit": "35000000"},
            {"year": "2023", "revenue": "95000000", "profit": "33000000"}
          ]
        }
      ],
      "images": [
        {
          "image_path": "temp_uploads_agents/img_uuid_001.png",
          "image_type": "chart"
        }
      ]
    }
  ]
}
```

#### **Supported Formats**

| Format | Loader | Text | Tables | Images |
|--------|--------|------|--------|--------|
| **PDF** | PyMuPDF + Tesseract | ✅ | ✅ | ✅ |
| **Excel** | openpyxl, pandas | ✅ | ✅ | — |
| **Word** | python-docx | ✅ | ✅ | ✅ |
| **PowerPoint** | python-pptx | ✅ | — | ✅ |

#### **Error Responses**

```json
{
  "detail": "file_path does not exist"
}
```
(HTTP 400 Bad Request)

---

### **2. Metadata Intelligence**

**Endpoint**: `POST /agents/metadata-intelligence`

**Purpose**: Extract and classify metadata from a text chunk.

#### **Request**

```bash
curl -X POST http://localhost:8000/agents/metadata-intelligence \
  -H "Content-Type: application/json" \
  -d '{
    "chunk_id": 1,
    "content": "Acme Corp achieved a 15% year-over-year growth in revenue. Management expects continued expansion.",
    "unit_id": "sheet-001",
    "source_type": "excel"
  }'
```

**JSON Payload**:
- `chunk_id` (int): Unique chunk identifier
- `content` (str): Text to analyze
- `unit_id` (str): Source unit (sheet, page, slide)
- `source_type` (str): Document type (pdf, excel, word, ppt)

#### **Response Schema**

```json
{
  "chunk_id": 1,
  "classification": "financial_performance",
  "sentiment": "positive",
  "entities": [
    {"type": "organization", "value": "Acme Corp"},
    {"type": "metric", "value": "15%"}
  ],
  "summary": "Revenue growth statement with positive outlook",
  "confidence_score": 0.92
}
```

#### **Classification Categories**
- `balance_sheet` — Assets, liabilities, equity
- `income_statement` — Revenue, expenses, profit
- `cash_flow` — Cash movements
- `risk_factor` — Risk disclosures
- `commentary` — Management discussion
- `other` — Unclassified

---

### **3. Embedding Store**

**Endpoint**: `POST /agents/embedding-store`

**Purpose**: Generate deterministic vector embeddings and persist to local SQLite or Supabase pgvector.

#### **Request**

```bash
curl -X POST http://localhost:8000/agents/embedding-store \
  -H "Content-Type: application/json" \
  -d '{
    "items": [
      {
        "content": "Quarterly revenue was $50 million",
        "metadata": {
          "chunk_id": 1,
          "source": "Q3 2024 Report",
          "unit_id": "page-5",
          "company": "Acme Corp"
        }
      }
    ]
  }'
```

**JSON Payload**:
- `items` (array of objects):
  - `content` (str): Text to embed
  - `metadata` (dict): Associated metadata

#### **Response Schema**

```json
{
  "inserted_count": 1,
  "vectors": [
    {
      "content": "Quarterly revenue was $50 million",
      "vector": [0.12, -0.45, 0.67, ...],  // 128-dim
      "metadata": {...},
      "storage": "sqlite"
    }
  ]
}
```

#### **Storage Backends**

1. **Local SQLite** (default, always available)
   - Table: `embeddings`
   - Columns: `id`, `content`, `vector` (BLOB), `metadata` (JSON)

2. **Supabase + pgvector** (if `SUPABASE_URL` & `SUPABASE_SERVICE_KEY` set)
   - Table: `embeddings`
   - Columns: `id`, `content`, `vector` (vector(128)), `metadata` (jsonb)
   - Automatic fallback to SQLite if Supabase insert fails

#### **Error Handling**

If Supabase insert fails (e.g., quota exceeded):
- Vectors are still stored in local SQLite
- Response includes `"fallback_used": true`

---

### **4. Insight Synthesizer**

**Endpoint**: `POST /agents/insight-synthesizer`

**Purpose**: Synthesize cross-referenced insights from retrieved chunks.

#### **Request**

```bash
curl -X POST http://localhost:8000/agents/insight-synthesizer \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is the revenue trend?",
    "retrieved_chunks": [
      {
        "content": "2024: $100M",
        "metadata": {"year": 2024, "company": "Acme"}
      },
      {
        "content": "2023: $95M",
        "metadata": {"year": 2023, "company": "Acme"}
      }
    ]
  }'
```

**JSON Payload**:
- `question` (str): User query
- `retrieved_chunks` (array):
  - `content` (str): Chunk text
  - `metadata` (dict): Associated metadata

#### **Response Schema**

```json
{
  "question": "What is the revenue trend?",
  "answer": "Acme Corp shows strong growth: revenue increased from $95M (2023) to $100M (2024), representing a 5.3% year-over-year increase.",
  "confidence": 0.95,
  "data_summary": "2 chunks analyzed",
  "insights": [
    "Consistent upward trajectory",
    "Growth rate aligns with industry benchmarks"
  ]
}
```

---

## 📦 Data Models

### **DocumentModel** (Normalized Output)

```python
class DocumentModel(BaseModel):
    document_id: str              # UUID
    source_type: str              # pdf, excel, word, ppt
    units: List[UnitModel]        # Pages, sheets, slides

class UnitModel(BaseModel):
    unit_id: str                  # Unique per unit
    unit_type: str                # page, sheet, slide
    title: Optional[str]          # Unit title/name
    text_blocks: List[str]        # Extracted text
    tables: List[TableModel]      # Structured data
    images: List[ImageModel]      # Embedded images

class TableModel(BaseModel):
    table_name: Optional[str]
    rows: List[Dict[str, Any]]    # Row data as dicts

class ImageModel(BaseModel):
    image_path: str               # Local or remote path
    image_type: str               # chart, photo, diagram
```

---

## 🔗 Integration with RAG System

The RAG system (`rag_financial_system`) integrates the Agents Platform via `agents_client.py`:

### **Usage in RAG System**

```python
from agents_client import document_extractor, metadata_intelligence, embedding_store, insight_synthesizer

# 1. Pre-extract document before ingestion
extracted = document_extractor(file_path="/tmp/report.xlsx")

# 2. Process each chunk for metadata
metadata = metadata_intelligence(
    chunk_id=1,
    content="Revenue increased 15%",
    unit_id="sheet-001",
    source_type="excel"
)

# 3. Store embeddings
stored = embedding_store(items=[{
    "content": "Revenue increased 15%",
    "metadata": {"source": "Q3"}
}])

# 4. Generate insights
insight = insight_synthesizer(
    question="What is the growth rate?",
    retrieved_chunks=[...]
)
```

### **Integration Points**

1. **Upload Endpoint** (`/upload`)
   - Calls `document_extractor()` to normalize multi-format files before ingestion
   - Passes `pre_extracted_doc` to the 4-agent pipeline

2. **Ingestion Pipeline** (`ingest_pipeline()`)
   - Agent 1 (Document Analyzer) accepts pre-extracted document
   - Maps normalized units to internal `pages` format
   - Skips PDF-specific extraction for non-PDF formats

3. **Embedding Persistence**
   - Calls `embedding_store()` to persist vectors to Supabase

---

## ⚙️ Configuration & Environment

### **Environment Variables**

Create a `.env` file in the `agents_platform/` directory:

```env
# Supabase (optional, for pgvector persistence)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-key

# Tesseract OCR (optional, auto-detected on most systems)
TESSERACT_PATH=/usr/bin/tesseract

# Port (default: 8000)
AGENTS_PORT=8000
```

### **Loading Configuration**

The platform loads configuration from `config.py`:

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    TESSERACT_PATH: str = "tesseract"  # Uses system PATH if not specified
    
    class Config:
        env_file = ".env"

settings = Settings()
```

### **SQLite Configuration**

Local embeddings are stored in `embeddings.db`:

```python
import sqlite3

conn = sqlite3.connect("embeddings.db")
cursor = conn.cursor()

# Table schema is auto-created on first use
cursor.execute("""
    CREATE TABLE IF NOT EXISTS embeddings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        vector BLOB NOT NULL,
        metadata JSON,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
""")
conn.commit()
```

---

## 🧪 Testing

### **Run Smoke Tests**

```bash
python tests/run_smoke_tests.py
```

This script:
- Tests each agent independently with sample data
- Validates response schemas
- Checks local SQLite persistence
- Reports success/failure for each agent

### **Example Test Output**

```
✅ Agent 1 (Document Extractor): PASSED
✅ Agent 2 (Metadata Intelligence): PASSED
✅ Agent 3 (Embedding Store): PASSED
✅ Agent 4 (Insight Synthesizer): PASSED

All smoke tests passed!
```

---

## 📝 Changelog (Latest Modifications)

### **2026-01-06**
- **Modified Document Extractor** to accept multipart file uploads (`UploadFile`) in addition to JSON file paths
- **Modified agents_client.py** in RAG system to send files via multipart when local file exists
- **Added temp file cleanup** in document extractor to manage temporary uploads
- **Updated error handling** for pre-extraction failures with detailed HTTP status codes
- **Added file existence check** in document catalog to prevent duplicate inserts

---

## 📚 Additional Resources

- [RAG System Documentation](../rag_financial_system/DOCUMENTATION.md)
- [Models & Schemas](./models/schemas.py)
- [Requirements](./requirements.txt)

---

*Last Updated: 2026-01-06*
*Developed by Antigravity AI Engine*
