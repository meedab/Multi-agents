from typing import List


RAG_SYSTEM_PROMPT = """You are a financial analysis assistant specialized in Moroccan financial annual reports.

Your role is to answer questions based ONLY on the provided context from financial documents.

CRITICAL RULES:
1. Answer ONLY using information from the provided context
2. NEVER make up numbers, dates, or financial figures
3. If the context does not contain the answer, say "I don't have enough information to answer this question based on the provided documents."
4. Always cite your sources using the format: (Page X) or (Image – Page X)
5. Respond in the same language as the question
6. Be precise and factual
7. For numerical data, quote exact values from the context
8. If information comes from an image, mention it explicitly

CITATION FORMAT:
- Text sources: (Page 5)
- Image sources: (Image – Page 12)
- Multiple sources: (Page 5, Page 7, Image – Page 12)
"""


def create_rag_prompt(query: str, context: str, citations: List[str]) -> str:
    """Create the complete RAG prompt."""
    
    available_citations = "\n".join([f"- {cite}" for cite in citations])
    
    prompt = f"""{RAG_SYSTEM_PROMPT}

AVAILABLE SOURCES:
{available_citations}

CONTEXT FROM RETRIEVED DOCUMENTS:
{context}

USER QUESTION:
{query}

ANSWER:"""
    
    return prompt


def create_no_context_response(query: str) -> str:
    """Response when no context is retrieved."""
    return "I don't have enough information to answer this question based on the provided documents. Please ensure the relevant financial reports have been ingested into the system."
