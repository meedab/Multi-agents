"""
Universal Agents Package

Generic, domain-agnostic document intelligence agents designed to work
with any document type (contracts, reports, memos, presentations, etc.).

These agents are independent from domain-specific implementations like
the RAG Financial System.
"""

from .metadata_agent import UniversalMetadataAgent
from .embedding_agent import UniversalEmbeddingAgent
from .chunking_agent import UniversalChunker

__all__ = [
    "UniversalMetadataAgent",
    "UniversalEmbeddingAgent",
    "UniversalChunker"
]
