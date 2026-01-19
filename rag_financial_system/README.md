# Financial RAG System - Complete Documentation

## System Overview

A 4-agent RAG (Retrieval-Augmented Generation) system for financial document analysis with a web interface.

### Architecture

#### Agent Pipeline
1. **Agent 1 - Document Analyzer**: Extracts text and images from PDFs
2. **Agent 2 - Metadata Intelligence**: Enriches chunks with contextual metadata using LLM
3. **Agent 3 - Embedding & Vector Store**: Generates embeddings and stores in Supabase
4. **Agent 4 - Insight Synthesizer**: Analyzes retrieved chunks and provides analyst-grade insights

#### Web Interface
- Upload financial documents (PDF)
- Ask questions about ingested documents
- View synthesized insights, red flags, and sources

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
Create `.env` file with:
```
# Redis
REDIS_HOST=...
REDIS_PORT=6379
REDIS_PASSWORD=...
REDIS_DB=...

# API Keys & Supabase (as before)
SUPABASE_URL=...
...
```

### 3. Setup Redis
Ensure a Redis server is accessible at the configured host/port.

### 4. Start the Workers (Background Processing)
```bash
cd rag_financial_system
$env:PYTHONPATH="."; python -m workers.run_workers
```

### 5. Start the API Gateway
```bash
cd rag_financial_system
python app.py
```

### 5. Access the Interface
Open your browser to: http://localhost:8000

## Usage

### Upload a Document
1. Go to the "Upload Document" tab
2. Select a PDF file
3. Enter company name and fiscal year
4. Click "Ingest Document"
5. Wait for processing to complete

### Ask Questions
1. Go to the "Ask Questions" tab
2. Type your question
3. Click "Ask"
4. View the AI-generated answer with:
   - Main answer
   - Global insights (cross-chunk patterns)
   - Red flags (risks/inconsistencies)
   - Confidence level
   - Source pages

## API Endpoints

### POST /upload
Upload and ingest a PDF document

**Form Data:**
- `file`: PDF file
- `company_name`: Company identifier
- `fiscal_year`: Year (YYYY format)

**Response:**
```json
{
  "status": "success",
  "details": {
    "total_pages": 23,
    "total_chunks": 52,
    "inserted": 51,
    "failed": 0
  }
}
```

### POST /ask
Query the RAG system

**Request Body:**
```json
{
  "question": "What are the main risks for TGCC?",
  "company_name": "TGCC",
  "fiscal_year": "2025"
}
```

**Response:**
```json
{
  "answer": "...",
  "global_insights": ["...", "..."],
  "red_flags": ["..."],
  "confidence_level": "high",
  "sources": [
    {"page": 4, "source": "report.pdf"}
  ]
}
```

## Agent Details

### Agent 4 - Insight Synthesizer

**Capabilities:**
- Cross-chunk pattern detection
- Financial risk identification
- Confidence assessment
- Evidence grounding

**Self-Validation:**
- Ensures at least one chunk was used
- Verifies insights are grounded in content
- Validates source attribution

### 🛡️ Modular Agent Access (Testing)
The system now exposes direct endpoints for internal testing of each agent, independent of the BullMQ chain:
- `POST /agents/document-analyzer`: Directly extract text/images from a file.
- `POST /agents/metadata-intelligence`: Enrich a JSON list of chunks with analyst-grade metadata.
- `POST /agents/insight-synthesizer`: Synthesize an answer from provided chunks.

### 📚 Interactive Swagger Documentation
Full API specification is available at:
- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

## Project Structure

```
rag_financial_system/
├── app.py                      # FastAPI server
├── config.py                   # Settings
├── requirements.txt
├── agents/
│   ├── agent_document.py       # PDF extraction
│   ├── agent_metadata.py       # Metadata enrichment
│   ├── agent_embedding.py      # Vector generation
│   └── agent_insight.py        # Insight synthesis (NEW)
├── rag/
│   ├── retriever.py            # Vector search
│   └── qa_pipeline.py          # Full QA flow
├── utils/
│   ├── validators.py           # Output validation
│   ├── pdf_utils.py
│   ├── image_utils.py
│   └── text_utils.py
├── web/
│   ├── index.html              # UI
│   ├── style.css
│   └── script.js
└── sql/
    └── schema.sql              # Database schema
```

## Features

### Document Processing
- Text and scanned PDF support
- OCR for images (Tesseract)
- Intelligent chunking
- Metadata enrichment via LLM

### RAG Retrieval
- Vector similarity search (pgvector + HNSW)
- Configurable threshold and top-k
- Metadata filtering support

### Insight Generation
- Multi-chunk synthesis
- Pattern detection
- Risk identification
- Confidence scoring
- Strict evidence grounding

### Web Interface
- Drag-and-drop file upload
- Real-time processing status
- Interactive Q&A
- Insight visualization
- Source attribution

## Validation

### Upload Validation
- PDF file type check
- File size limits
- Required fields enforcement

### Query Validation
- Non-empty question check
- Database connectivity
- Chunk retrieval verification

### Output Validation
- Agent 4 self-checks
- Source attribution
- JSON schema compliance

## Technologies

- **Backend**: FastAPI, Python 3.11+
- **Frontend**: Vanilla HTML/CSS/JS
- **LLM**: LiteLLM (OpenAI-compatible)
- **Database**: Supabase (PostgreSQL + pgvector)
- **OCR**: Tesseract (fra + ara)
- **PDF**: PyMuPDF, pdf2image

## Production Deployment

1. Set environment variables
2. Configure CORS for your domain
3. Use production WSGI server (e.g., Gunicorn)
4. Enable HTTPS
5. Set up monitoring and logging
6. Configure rate limiting

## Troubleshooting

### "No modules named 'agents'"
Ensure you're running from `rag_financial_system/` directory

### PDF Upload Fails
Check file permissions and temp directory access

### No Search Results
Verify:
- Documents are ingested
- Supabase function exists
- Embedding model is accessible

### Agent 4 Low Confidence
- Query may be too broad
- Document may not contain relevant info
- Try rephrasing question

## Support

For issues or questions, check:
- Logs in terminal output
- Browser console (F12)
- `/health` endpoint status
