import requests
import os
from typing import Any, Dict, List, Optional
from config import settings


AGENTS_BASE = settings.AGENTS_PLATFORM_URL.rstrip("/")


def document_extractor(file_path: str, company_id: Optional[str] = None, fiscal_year: Optional[str] = None, timeout: int = 30) -> Dict[str, Any]:
    url = f"{AGENTS_BASE}/agents/document-extractor"
    payload = {"file_path": file_path, "company_id": company_id, "fiscal_year": fiscal_year}
    # If the file exists locally, prefer multipart upload so the agents platform
    # does not need access to our filesystem.
    if file_path and os.path.exists(file_path):
        with open(file_path, "rb") as fh:
            files = {"file": (os.path.basename(file_path), fh)}
            resp = requests.post(url, files=files, data={"company_id": company_id or "", "fiscal_year": fiscal_year or ""}, timeout=timeout)
    else:
        resp = requests.post(url, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def metadata_intelligence(chunk_id: int, content: str, unit_id: str, source_type: str, timeout: int = 15) -> Dict[str, Any]:
    url = f"{AGENTS_BASE}/agents/metadata-intelligence"
    payload = {"chunk_id": chunk_id, "content": content, "unit_id": unit_id, "source_type": source_type}
    resp = requests.post(url, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def embedding_store(items: List[Dict[str, Any]], timeout: int = 30) -> Dict[str, int]:
    url = f"{AGENTS_BASE}/agents/embedding-store"
    resp = requests.post(url, json=items, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def insight_synthesizer(question: str, retrieved_chunks: List[Dict[str, Any]], timeout: int = 30) -> Dict[str, Any]:
    url = f"{AGENTS_BASE}/agents/insight-synthesizer"
    payload = {"question": question, "retrieved_chunks": retrieved_chunks}
    resp = requests.post(url, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()
