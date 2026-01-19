# BullMQ Transformation Manifest

The following files constitute the new BullMQ-based event-driven architecture.

## 1. Documentation & Design
- **[ARCHITECTURE_BULLMQ.md](./ARCHITECTURE_BULLMQ.md)**
  - Contains the Textual Architecture Diagram.
  - Contains the Job Dependency Graph.
  - Explains the Worker mapping and Data Flow.

## 2. Infrastructure
- **[queue_factory.py](./queue_factory.py)**
  - Redis connection logic.
  - Queue definitions and factory methods.
- **[config.py](./config.py)**
  - Updated to include Redis host/port settings.

## 3. Producer (API Layer)
- **[app.py](./app.py)**
  - Refactored to REMOVE direct agent calls.
  - **`POST /upload`**: Now enqueues a job to the `extract_document` queue with retry policies.
  - **`GET /upload/status/{id}`**: Reads status from Supabase (updated by workers).
  - **`POST /ask`**: Strictly synchronous, query-only.

## 4. Consumers (Worker Layer)
- **[workers/definitions.py](./workers/definitions.py)**
  - Contains the logic for all 7 workers (`extract`, `ocr`, `chunk`, `metadata`, `embed`, `persist`, `finalize`).
  - Implements the "Chained" execution pattern (Success -> Enqueue Next).
  - Handles artifact storage in JSON files to keep Redis payloads light.
  - Updates Supabase catalog progress/status.
- **[workers/run_workers.py](./workers/run_workers.py)**
  - Async entry point to spin up all workers in a single process (for ease of deployment).

## 5. Execution
**To run the system:**
1. Ensure Redis is running on `192.168.100.59:6379`.
2. **Move to the system directory**:
   ```bash
   cd rag_financial_system
   ```
3. Start the API:
   ```bash
   python app.py
   ```
4. Start the Workers (in a separate terminal inside `rag_financial_system`):
   ```bash
   $env:PYTHONPATH="."
   python -m workers.run_workers
   ```
