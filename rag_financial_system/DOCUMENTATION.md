# 🏦 Enterprise Financial RAG System - Comprehensive Technical Documentation

This document provides a deep dive into the architecture, methodologies, and technical implementation of the Financial RAG (Retrieval-Augmented Generation) system.

---

## 🌟 1. System Overview
The **Enterprise Financial RAG** is a sophisticated 4-agent pipeline designed to transform complex, multi-page financial PDF reports into a queryable knowledge graph. It handles both structured text and visual data (charts/tables) using a combination of high-fidelity PDF extraction and OCR.

---

## 🛠️ 2. Technical Stack & Tools

### **Core Backend**
- **Python 3.11+**: The primary programming language.
- **FastAPI**: Asynchronous web framework for the API layer.
- **Uvicorn**: High-performance ASGI server.
- **Pydantic v2**: Data validation and settings management.

### **AI & LLM Orchestration**
- **LiteLLM**: A unified interface to call 100+ LLMs (OpenAI, Anthropic, etc.).
- **OpenAI Models**: 
    - `gpt-4o-mini`: Default model for synthesis and metadata generation.
    - `text-embedding-3-small`: Primary embedding model (1536 dims).
- **LangChain**: Specifically the `RecursiveCharacterTextSplitter` for intelligent document chunking.

### **Document Processing & Vision**
- **PyMuPDF (fitz)**: High-speed PDF parsing, text extraction, and vector rendering.
- **Tesseract OCR (v5.0+)**: Optical Character Recognition for scanned pages and chart images.
- **Pillow (PIL)**: Image processing and optimization before storage.
- **pdf2image**: Converts PDF pages to high-quality images for OCR.

### **Database & Vector Search**
- **Supabase (PostgreSQL)**: Managed database hosting.
- **pgvector**: PostgreSQL extension for high-dimensional vector similarity search.
- **HNSW Indexing**: Hierarchical Navigable Small World algorithm for ultra-fast vector retrieval.

---

## 📊 3. Data Methodologies

### **A. Ingestion & Chunking**
The system uses a tiered chunking strategy to maintain semantic integrity:

| Parameter | Value | Description |
|-----------|-------|-------------|
| **Standard Chunk Size** | `700` chars | Optimized for high semantic density. |
| **Chunk Overlap** | `150` chars | Ensures context continuity between segments. |
| **OCR Chunk Size** | `600` chars | Slightly smaller to account for OCR noise. |
| **Separators** | `["\n\n", "\n", ". ", " ", ""]` | Prioritizes logical paragraph and sentence breaks. |

### **B. Hybrid Search Strategy**
The system doesn't rely solely on vectors. It uses an **Action-Specific Hybrid Search**:
1. **Semantic (Vector)**: `1 - (embedding <=> query_embedding)`.
2. **Keyword (FTS)**: PostgreSQL `tsvector` with French language configuration.
3. **Weighting**:
    - Default: `Vector(1.0)` + `Keyword(1.2)`.
    - Numeric/Table Queries: `Vector(1.0)` + `Keyword(0.8)` (Boosts OCR precision).

### **C. Smart Fallback Mechanism**
- **Embeddings**: If the cloud API fails (e.g., Quota 429), the system automatically hot-swaps to a **local `all-MiniLM-L6-v2` model**.
- **Synthesis**: If the LLM is unavailable, Agent 4 switches to a **High-Speed Structural Fallback**, presenting raw relevant passages directly.

---

## 🤖 4. The 4-Agent Pipeline

### **Integration with Agents Platform**

As of January 2026, the RAG system has been refactored to leverage the external **Agents Platform** for document extraction. The system now follows a two-tier architecture:

1. **Tier 1 (Agents Platform)**: Stateless, format-agnostic document parsing
   - Pre-extracts documents (PDF, Excel, Word, PPT) into a normalized format
   - Returns a unified `DocumentModel` via HTTP

2. **Tier 2 (RAG System)**: Business logic and knowledge graph construction
   - Accepts pre-extracted documents or falls back to local PDF processing
   - Applies domain-specific agents (Metadata, Embedding, Insight)
   - Persists to Supabase knowledge graph

### **Agent 1: Document Analyzer (`agents/agent_document.py`)**
- **Function**: `process_pdf_with_images()` + remote extraction support
- **Logic**: 
    - Detects file format (PDF, Excel, Word, PPT) by extension
    - For non-PDF formats: Calls Agents Platform `/agents/document-extractor` via HTTP multipart upload
    - Maps normalized `DocumentModel` units to internal `pages` format
    - For PDF: Falls back to local PyMuPDF + Tesseract processing
    - Extracts `XObject` images and renders vector graphics as HD images
    - Performs basic text cleaning (`clean_text()`)

**New: Pre-Extraction Flow in `/upload` Endpoint**

When a file is uploaded via `/upload`:
1. File is saved temporarily
2. Optional call to remote `/agents/document-extractor` (if Agents Platform is running)
3. Normalized document is passed to `ingest_pipeline()` as `pre_extracted_doc`
4. If pre-extraction fails, graceful fallback to local processing

### **Agent 2: Metadata Intelligence (`agents/agent_metadata.py`)**
- **Function**: `run()` -> `_process_chunk_batch()`
- **Logic**: 
    - Batches 5 chunks per LLM call to optimize tokens
    - Classifies chunks (e.g., `balance_sheet`, `risk_factor`)
    - Extracts sentiment and key entities
    - Can call Agents Platform `/agents/metadata-intelligence` for deterministic metadata

### **Agent 3: Embedding & Store (`agents/agent_embedding.py`)**
- **Function**: `run()`
- **Logic**: 
    - Processes 100 chunks per batch
    - Calls `utils/embedding_utils.py` for cloud-to-local adaptive embedding
    - Can call Agents Platform `/agents/embedding-store` for deterministic vectors
    - Performs batch upsert to Supabase `financial_documents`

### **Agent 4: Insight Synthesizer (`agents/agent_insight.py`)**
- **Function**: `run()` & `stream_run()`
- **Logic**: 
    - Cross-references retrieved chunks
    - Generates Markdown tables for financial data
    - Provides analytical "Red Flags" and "Confidence Scores"
    - Can call Agents Platform `/agents/insight-synthesizer` for synthesis

---

## 🛠️ 5. Key Utility Functions

### **`utils/pdf_utils.py`**
- `extract_xobject_images()`: Low-level PDF image extraction.
- `is_scanned_page()`: Heuristic check using text density.
- `has_vector_graphics()`: Detects path-drawing operations (likely charts).

### **`utils/calculator.py`**
- `FinancialCalculator.extract_and_calculate()`: A local regex-based engine to verify numbers mentioned in text.
- `_calculate_sum()`: Heuristic sum extraction for basic verification.

### **`rag/retriever.py`**
- `retrieve()`: The core search orchestrator.
- **Reranker**: Uses a `CrossEncoder` model (`ms-marco-MiniLM-L-2-v2`) to refine top results.

### **`utils/file_converter.py`** (New)
- **Universal File Router**: Locally handles non-PDF files (DOCX, PPTX, XLSX, Images) without requiring external services.
- **Normalization**: Converts all formats into the strict `pages_data` structure required by the pipeline.
- **Image Extraction**: Extracts embedded images from DOCX/PPTX and standardizes them for the OCR pipeline.

---

## 🗄️ 6. Database Schema (`sql/schema.sql`)

- **`documents_catalog`**: Tracks filenames, processing progress, and status.
- **`financial_documents`**: Core table with `content`, `metadata` (JSONB), and `embedding` (VECTOR).
- **`document_assets`**: Stores images (tables/charts) with their OCR text and unique vector embeddings.

---

## 🚀 7. API Endpoints

### **RAG System Endpoints** (Port 8001)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/upload` | Starts the multi-agent ingestion pipeline in the background with optional pre-extraction. |
| `GET`  | `/upload/status/{id}` | Polls real-time progress (Extraction -> Metadata -> Embedding). |
| `POST` | `/ask` | Standard RAG query (Structured AI JSON response). |
| `POST` | `/ask/stream` | Experimental SSE streaming for the AI response. |
| `GET`  | `/library` | Lists all ingested documents. |
| `POST` | `/compare` | Deep side-by-side comparison of two documents. |

### **Agents Platform Endpoints** (Port 8000)

**See [Agents Platform DOCUMENTATION](../agents_platform/DOCUMENTATION.md) for complete details.**

| Method | Endpoint | Description | Input | Output |
|--------|----------|-------------|-------|--------|
| `POST` | `/agents/document-extractor` | Parse & normalize multi-format documents | Multipart file OR JSON file_path | Normalized DocumentModel (JSON) |
| `POST` | `/agents/metadata-intelligence` | Extract & classify metadata from text | JSON (chunk_id, content, unit_id, source_type) | Classification, sentiment, entities |
| `POST` | `/agents/embedding-store` | Generate vectors & persist to DB | JSON (array of content + metadata) | Vector ID + storage status |
| `POST` | `/agents/insight-synthesizer` | Synthesize insights from chunks | JSON (question, retrieved_chunks) | Synthesized answer + analysis |

---

##  8. Architecture Changes (January 2026)

### **Before: Monolithic Architecture**
- All document processing logic embedded in RAG system
- Limited to PDF format
- Synchronous processing (blocking API)

### **After: Hybrid Asynchronous Architecture**
- **Orchestration**: **BullMQ (Redis)** manages a strictly ordered, asynchronous worker chain.
- **Document Processing**: **Hybrid Strategy**:
    1.  **Local Fast-Path**: Uses `utils/file_converter.py` for immediate, mostly-local extraction of DOCX, PPTX, XLSX, and Images.
    2.  **Remote Fallback**: Calls **Agents Platform** (tier-1) if local processing fails or for specialized heavy lifting.
- **Microservices**: Agents Platform provides stateless HTTP endpoints for specialized tasks, while RAG handles stateful ingestion.

### **Key Integration Changes**

| Component | Change | Benefit |
|-----------|--------|---------|
| **Orchestrator** | Added **BullMQ + Redis** | Robust retries, non-blocking uploads, better observability |
| **File Support** | Added **Local Universal Router** | Native support for DOCX/PPTX/XLSX without network overhead |
| **Ingestion** | Moved to **Async Workers** | API returns immediately; processing scales independently |
| **Comparison** | Added `agents_client.py` | Optional offloading to Agents Platform for resilience |

### **Configuration for Multi-Service Setup**

In `rag_financial_system/.env`:
```env
AGENTS_PLATFORM_URL=http://localhost:8000
```

In `agents_platform/.env`:
```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-key
```

---

## �🔍 9. Exhaustive Function Mapping

### **Backend Core (`app.py`)**
- `ingest_pipeline()`: Orchestrates the background sequential execution of Agents 1-4.
- `update_progress()`: Thread-safe progress reporting to Supabase.
- `process_single_page_raw()`: Parallel worker for page-level OCR and extraction.
- `upload_document()`: Entry point for file ingestion.
- `ask_question()` / `ask_question_stream()`: Entry points for RAG queries.

### **Document Intelligence (`utils/`)**
- **`image_utils.py`**:
    - `extract_text_from_image()`: Wrapper for Tesseract OCR with image preprocessing.
- **`text_utils.py`**:
    - `clean_text()`: Standardizes whitespace and removes encoding artifacts.
    - `chunk_text()`: High-level wrapper for LangChain splitters.
- **`query_router.py`**:
    - `QueryRouter.normalize_and_route()`: Uses LLM to clean user questions and detect if "calculations" are needed.
- **`validators.py`**:
    - `validate_agent1_output()` / `validate_agent2_output()`, etc.: Strict schema validation to ensure pipeline reliability.

### **RAG Engine (`rag/`)**
- **`retriever.py`**:
    - `RAGRetriever.retrieve()`: Performs Hybrid SQL search + Neural Reranking.
- **`qa_pipeline.py`**:
    - `QAPipeline.answer_question()`: Orchestrates Router -> Retriever -> Calculator -> Insight Agent.
    - `_get_cache_key()`: MD5-based caching for frequent questions.

---

## 🔐 10. Environment Variables (`.env`)

### **RAG System (rag_financial_system)**

```env
# Supabase configuration
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-key

# LLM configuration
LITELLM_API_KEY=your-litellm-api-key
LITELLM_MODEL=gpt-4o-mini
LITELLM_API_BASE=https://api.openai.com/v1

# Embedding model
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_API_KEY=your-openai-api-key

# Tesseract OCR
TESSERACT_PATH=C:\Program Files\Tesseract-OCR\tesseract.exe

# Agents Platform integration (NEW)
AGENTS_PLATFORM_URL=http://localhost:8000
```

### **Agents Platform (agents_platform)**

```env
# Supabase configuration (optional, for pgvector persistence)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-key

# Tesseract OCR
TESSERACT_PATH=C:\Program Files\Tesseract-OCR\tesseract.exe

# Port
AGENTS_PORT=8000
```

---

## 📚 11. Quick Start Guide

### **Start Both Services**

**Terminal 1 - Agents Platform**:
```bash
cd agents_platform
python -m uvicorn app:app --port 8000 --reload
```

**Terminal 2 - RAG System**:
```bash
cd rag_financial_system
python -m uvicorn app:app --port 8001 --reload
```

### **Test Upload (Excel File)**

```bash
curl -X POST http://localhost:8001/upload \
  -F "file=@sample_financial.xlsx" \
  -F "company_name=Acme Corp" \
  -F "fiscal_year=2024"
```

**Response**:
```json
{
  "status": "started",
  "document_id": 42,
  "message": "Ingestion pipeline started in background."
}
```

### **Check Status**

```bash
curl http://localhost:8001/upload/status/42
```

### **Ask a Question**

```bash
curl -X POST http://localhost:8001/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is the revenue trend?",
    "company_name": "Acme Corp",
    "fiscal_year": "2024"
  }'
```

---

## 📝 12. Changelog

### **January 2026**
- ✅ Created `agents_platform/` with 4 independent HTTP agents
- ✅ Implemented multi-format document loaders (PDF, Excel, Word, PPT)
- ✅ Added multipart file upload support to `/agents/document-extractor`
- ✅ Integrated Agents Platform with RAG system via `agents_client.py`
- ✅ Added pre-extraction flow in `/upload` endpoint
- ✅ Implemented document duplicate detection in catalog
- ✅ Added deterministic vector generation with SQLite fallback
- ✅ Comprehensive documentation for both systems

---

*Documentation developed by Antigravity AI Engine.*
*Last Updated: 2026-01-06*
