
import logging
import json
import litellm
from typing import Dict, Any, List
from config import settings

async def synthesize_answer(context_package: Dict[str, Any]) -> Dict[str, Any]:
    """
    Internal RAG synthesis logic. This is NOT an agent, but a direct compute function
    used by the query layer.
    """
    question = context_package.get("question", "")
    chunks = context_package.get("chunks", [])
    history = context_package.get("history", [])
    
    # Simple build prompt (logic adapted from former Agent 4 but stripped of 'Agent' identity)
    context_parts = []
    for i, chunk in enumerate(chunks):
        meta = chunk.get("metadata", {})
        page = meta.get("page", "?")
        context_parts.append(f"[Page {page}]:\n{chunk.get('content', '')}")
    
    context_str = "\n\n".join(context_parts)
    
    system_prompt = f"""
    ACT AS A HIGH-LEVEL PROFESSIONAL SUBJECT MATTER EXPERT.
    
    CONTEXT:
    {context_str}
    
    RELEVANT DATA / INSIGHTS:
    {json.dumps(context_package.get("calculations", {}))}
    
    Provide a professional, authoritative, and helpful Answer based ONLY on the provided context.
    
    STRICT OUTPUT FORMAT (JSON ONLY):
    {{
      "answer": "<natural and comprehensive answer>",
      "summary": "<1-2 sentence executive summary>",
      "key_takeaways": [...],
      "sources": [...]
    }}
    """
    
    try:
        response = await litellm.acompletion(
            model=settings.LITELLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                *history[-5:],
                {"role": "user", "content": question}
            ],
            api_key=settings.LITELLM_API_KEY or settings.OPENAI_API_KEY,
            api_base=settings.LITELLM_API_BASE,
            temperature=0.2,
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        
        # Add sources from context
        result["sources"] = []
        seen = set()
        for c in chunks:
            p = c.get("metadata", {}).get("page")
            if p and p not in seen:
                result["sources"].append({"page": p})
                seen.add(p)
                
        return result
    except Exception as e:
        logging.error(f"Synthesis failed: {e}")
        return {"answer": f"Error generating answer: {e}", "sources": []}

async def stream_synthesize_answer(context_package: Dict[str, Any]):
    """Streaming version for query layer."""
    # Simplified streaming implementation
    question = context_package.get("question", "")
    chunks = context_package.get("chunks", [])
    history = context_package.get("history", [])
    
    # ... prompt logic ...
    # Yielding blocks for API consumption
    # (For brevity, using a simpler version in this example)
    response = await synthesize_answer(context_package)
    yield json.dumps(response)
