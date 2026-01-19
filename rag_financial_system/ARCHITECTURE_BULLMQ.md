# Financial RAG System - BullMQ Architecture

## **1. System Overview**

This architecture replaces the monolithic ingestion pipeline with a decoupled, event-driven architecture using **BullMQ** (Redis) for orchestration. The system enforces strict isolation between ingestion (asynchronous workers) and query (synchronous API).

### **Core Components**

*   **API Gateway (FastAPI)**: Accepts uploads/queries. Pushes jobs to Redis. No direct calling of Agents.
*   **Orchestrator (BullMQ)**: Manages job queues, ensuring sequential execution and retries.
*   **Worker Fleet**: Isolated Python processes, each handling a specific stage of the ingestion pipeline.
*   **State Store (Supabase)**:
    *   `documents_catalog`: Tracks job status (processing, failed, active) & progress.
    *   `document_assets`: Stores images/charts.
    *   `financial_documents` (pgvector): Stores text embeddings.
    *   **Object Storage**: Stores intermediate artifacts (JSON payloads) between workers to avoid Redis payload limits.

---

## **2. Architecture Diagram**

```mermaid
graph TD
    subgraph "API Layer (Synchronous)"
        Client -->|POST /upload| API[FastAPI Gateway]
        Client -->|GET /status| API
        Client -->|POST /ask| API
        API -.->|Read Status| DB[(Supabase DB)]
        API -.->|Vector Search| PGV[(pgvector)]
    end

    subgraph "Orchestration Layer (BullMQ/Redis)"
        API -- "1. Enqueue Job" --> Q_Extract[Queue: extract_document]
        
        Q_Extract --> W_Extract[Worker: Document Extractor]
        W_Extract -- "2. Enqueue" --> Q_OCR[Queue: process_images]
        
        Q_OCR --> W_OCR[Worker: Image Processor]
        W_OCR -- "3. Enqueue" --> Q_Chunk[Queue: chunk_document]
        
        Q_Chunk --> W_Chunk[Worker: Chunker]
        W_Chunk -- "4. Enqueue" --> Q_Meta[Queue: generate_metadata]
        
        Q_Meta --> W_Meta[Worker: Metadata Agent]
        W_Meta -- "5. Enqueue" --> Q_Embed[Queue: generate_embeddings]
        
        Q_Embed --> W_Embed[Worker: Embedding Agent]
        W_Embed -- "6. Enqueue" --> Q_Persist[Queue: persist_assets]
        
        Q_Persist --> W_Persist[Worker: Asset Persister]
        W_Persist -- "7. Enqueue" --> Q_Insight[Queue: generate_insights]

        Q_Insight --> W_Insight[Worker: Insight Synthesizer]
        W_Insight -- "8. Enqueue" --> Q_Ready[Queue: finalize_document]
        
        Q_Ready --> W_Ready[Worker: Finalizer]
    end

    subgraph "Storage & State"
        W_Extract -->|Save Raw Pages| ObjStore[Supabase Storage]
        W_OCR -->|Read Pages / Save OCR| ObjStore
        W_Meta -->|Read Chunks / Save Enriched| ObjStore
        W_Embed -->|Upsert Vectors| PGV
        W_Insight -->|Save Document Summary| DB
        W_Ready -->|Update Status=Active| DB
    end
```

---

## **3. Job Dependency Graph & Data Flow**

Each step reads input from the previous step (via Object Storage or Job Data) and passes `document_id` to the next.

| Step | Queue Name | Worker | Input Data | Responsibility | Output (to next step/Store) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | `extract_document` | `DocumentExtractor` | `{pdf_path, company, year, doc_id}` | Extract text/structure from PDF. | `pages_json_path` |
| **2** | `process_images` | `ImageProcessor` | `{doc_id, pages_json_path}` | Extract images, run OCR, upload images. | `ocr_enriched_pages_path` |
| **3** | `chunk_document` | `Chunker` | `{doc_id, ocr_enriched_pages_path}` | Split text into chunks using recursive splitters. | `chunks_json_path` |
| **4** | `generate_metadata` | `MetadataAgent` | `{doc_id, chunks_json_path}` | Analyze chunks for financial context (Agent 2). | `enriched_chunks_path` |
| **5** | `generate_embeddings` | `EmbeddingAgent` | `{doc_id, enriched_chunks_path}` | Generate vectors (Agent 3). | `embeddings_ready_path` |
| **6** | `persist_assets` | `AssetPersister` | `{doc_id, ...}` | Bulk insert vectors & assets to Supabase. | `Store Result` |
| **7** | `generate_insights` | `InsightSynthesizer` | `{doc_id, ...}` | Generate document summary (Agent 4). | `summary_stored` |
| **8** | `finalize_document` | `Finalizer` | `{doc_id}` | Mark document as 'ingested' in Catalog. | `Status Update` |

---

## **4. Worker Implementation Principle**

*   **Atomic**: Each worker does one thing.
*   **Idempotent**: Can be retried safe (upserts instead of inserts where possible).
*   **Chained**: Success of Worker N triggers Enqueue of Worker N+1.
*   **Failure**: Failures stop the chain. Dead Letter Queue captures failed jobs for inspection.

## **5. Isolation Rules**

1.  **NO HTTP**: Workers never expose ports.
2.  **Shared Nothing**: Workers share **only** `document_id` and paths to Storage.
3.  **Strict Timeouts**: Each job has a specific timeout.
