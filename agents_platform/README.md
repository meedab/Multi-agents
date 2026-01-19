# 🤖 Enterprise Agents Platform v2.2

Comprehensive, standardized, and intelligent multi-agent platform for document intelligence.

## 🚀 NEW: Enterprise Document Extractor API (V2)

The `document-extractor` agent now exposes a production-grade endpoint for full document processing with external image hosting and LLM summarization.

### Endpoint
`POST /agents/document-extractor`

### Features
*   **Universal Input**: PDF, Office (DOCX, XLSX, PPTX), Images, Text.
*   **Intelligent Routing**: Automatically selects strategy (Native, OCR, Hybrid).
*   **Image Hosting**: Extracts images and uploads them to your external bucket (Tybotflow/compatible).
*   **LLM Intelligence**: Generates executive summary, action items, and extracts metadata.
*   **Standardized Output**: Returns `DocumentContract` v1.0 + `ExtendedAgentResponse`.

### Usage (cURL)

```bash
curl -X POST http://localhost:8000/agents/document-extractor \
  -F "file=@/path/to/invoice.pdf" \
  -F "bucketname=my-company-bucket" \
  -F "token=YOUR_EXTERNAL_UPLOAD_TOKEN"
```

> **Note**: LLM API key and model are configured via environment variables (`.env` file).

### Response Format
```json
{
  "agent_name": "content_extractor",
  "agent_version": "2.0",
  "correlation_id": "uuid...",
  "document": {
    "schema_version": "1.0",
    "pages": [
      {
        "page_number": 1,
        "text": "Content...",
        "images": [
            {
                "image_path": "https://api.tybotflow.com/.../img.png",
                "upload_status": "success"
            }
        ]
      }
    ],
    "global_metadata": { ... }
  },
  "summary": {
    "summary_text": "Executive summary...",
    "topics": ["Financial", "Q3"],
    "action_items": ["Verify tax rate"]
  }
}
```

### Configuration (.env)
```ini
# External Upload API
UPLOAD_API_URL=https://api.tybotflow.com/api/v1/domains/{bucket}/upload

# LiteLLM Configuration
LITELLM_API_KEY=sk-iTTook_nHW9Znh7rXdWoRQ
LITELLM_MODEL=openai/gpt-4.1-mini
LITELLM_API_BASE=https://toknroutertybot.tybotflow.com/

# OCR (Optional)
TESSERACT_PATH=/usr/bin/tesseract
```

---

## 🏗️ Core Architecture (V2.1)

### 1. Universal "Any-File" Support
- **Documents**: PDF, DOCX, XLSX, PPTX, CSV
- **Images**: PNG, JPG, TIFF, BMP (Native OCR)
- **Web**: HTML, Markdown, Plain Text

### 2. Intelligent Routing & Quality Gates
- **MIME Inspection**: Deep file type detection.
- **Language & PII**: Auto-detects language and redacts private data.
- **Fallbacks**: Graceful degradation if specialized loaders fail.

### 3. Pipeline Orchestration
`POST /pipeline/run` handles the multi-agent chain (Extractor -> Metadata -> Embedding).

## 🛠️ Components

- **Document Extractor**: V2 Service with Image Uploads & Summaries.
- **Metadata Intelligence**: Category-aware enrichment, PII redaction.
- **Embedding Store**: Adaptive embedding.
- **Insight Synthesizer**: Analysis & Visual hooks.

---
*Developed by Antigravity AI Engine.*
*Last Updated: January 2026*
