# Universal Document Intelligence & RAG System

This repository contains a state-of-the-art, multi-agent document processing pipeline and a high-performance RAG (Retrieval-Augmented Generation) system.

## 🌟 Key Features

-   **Universal Document Intelligence**: Process PDF, DOCX, XLSX, PPTX, and Images with specialized agents.
-   **Advanced Extraction Engine**: Multi-agent orchestration (Extractor, Metadata, Embedding, Insight) for deep document understanding.
-   **Asynchronous Processing**: Powered by BullMQ and Redis for high-scale, reliable background processing.
-   **Intelligent Metadata**: Automatic detection of topics, entities, sentiment, and document classification using LLMs.
-   **Enterprise RAG**: High-fidelity retrieval and synthesis system optimized for professional complex documents.
-   **Standardized API**: Versioned RESTful API built with FastAPI.

## 🏗️ Project Structure

-   `agents_platform/`: The core document intelligence engine with multi-agent orchestration.
-   `rag_financial_system/`: The user-facing RAG platform for ingestion, search, and Q&A.
-   `docker-compose.yml`: For quick deployment of infrastructure (Redis, etc.).

## 🚀 Getting Started

### Prerequisites

-   Python 3.10+
-   Redis Server
-   Supabase Account (for vector storage)
-   LLM API Keys (LiteLLM compatible)

### Setup

1.  **Clone the repository**:
    ```bash
    git clone <your-repo-url>
    cd pipeligne-insert-doc-rag
    ```

2.  **Configuration**:
    Copy `.env.example` to `.env` in both `agents_platform/` and `rag_financial_system/` and fill in your credentials.

3.  **Start Infrastructure**:
    ```bash
    docker-compose up -d
    ```

4.  **Run Agents Platform**:
    ```bash
    cd agents_platform
    pip install -r requirements.txt
    python -m uvicorn app:app --port 8000
    python workers/agent_worker.py
    ```

5.  **Run RAG System**:
    ```bash
    cd rag_financial_system
    pip install -r requirements.txt
    python -m uvicorn app:app --port 8001
    python workers/run_workers.py
    ```

## 📖 Documentation

Detailed documentation for each sub-system can be found in their respective directories:
-   [Agents Platform Documentation](./agents_platform/README.md)
-   [RAG System Documentation](./rag_financial_system/README.md)

## 🛡️ License

Private / Confidential.
