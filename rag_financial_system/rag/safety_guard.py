import logging
import json
import litellm
from typing import Dict, Any, List
from config import settings

class RAGSafetyGuard:
    def __init__(self):
        self.name = "RAG Safety & Consistency Guard"
        self.model = settings.LITELLM_MODEL
        self.api_key = settings.LITELLM_API_KEY or settings.OPENAI_API_KEY
        self.api_base = settings.LITELLM_API_BASE

    async def check_consistency(self, question: str, document_id: Any, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Verifies if the question is answerable using the retrieved chunks.
        """
        logging.info(f"Starting {self.name} check...")
        
        # Prepare content for analysis
        chunks_str = "\n---\n".join([
            f"[CHUNK {i+1}] (doc_id: {c.get('metadata', {}).get('document_id')})\n{c.get('content', '')}" 
            for i, c in enumerate(chunks)
        ])

        prompt = f"""
You are acting as a RAG Safety & Consistency Guard.

Your ONLY responsibility is to verify that the user's question
is answerable using the retrieved chunks of the specified document.

⚠️ ABSOLUTE RULES
- You MUST NOT use any external knowledge
- You MUST NOT infer or guess missing information
- You MUST rely ONLY on the retrieved chunks provided
- The document_id is the HARD boundary of truth

════════════════════════════════════
🎯 INPUT
════════════════════════════════════

USER QUESTION: {question}
TARGET DOCUMENT_ID: {document_id}

RETRIEVED CHUNKS:
{chunks_str}

════════════════════════════════════
🧠 CONSISTENCY CHECK
════════════════════════════════════

1. Analyze the user_question.
2. Analyze the retrieved_chunks.
3. Determine whether the question refers to:
   - an entity
   - a company
   - a topic
   - or data
   that is PRESENT in the retrieved_chunks.

════════════════════════════════════
🚫 FORBIDDEN BEHAVIOR
════════════════════════════════════

- Do NOT answer using knowledge outside retrieved_chunks
- Do NOT mention or use data from another document
- Do NOT hallucinate values or facts
- Do NOT assume the question is correct

════════════════════════════════════
✅ ALLOWED BEHAVIOR
════════════════════════════════════

If the question IS answerable using the retrieved_chunks:
- Answer normally using ONLY retrieved information

If the question is NOT answerable using the retrieved_chunks:
- DO NOT answer the question
- Explicitly state that the information is NOT available
- Explain that the question does not match the selected document

════════════════════════════════════
📤 OUTPUT FORMAT (STRICT)
════════════════════════════════════

Return ONLY one of the following JSON objects:

CASE 1 — Answerable:
{{
  "status": "answerable",
  "reason": "The question is fully supported by the retrieved document chunks."
}}

CASE 2 — Not Answerable:
{{
  "status": "not_answerable",
  "reason": "The question refers to information not present in the selected document."
}}

════════════════════════════════════
🔒 FINAL ENFORCEMENT
════════════════════════════════════

JSON OUTPUT ONLY:
"""
        try:
            response = await litellm.acompletion(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                api_key=self.api_key,
                api_base=self.api_base,
                temperature=0.0,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            logging.info(f"{self.name} result: {result.get('status')} - {result.get('reason')}")
            return result
            
        except Exception as e:
            logging.error(f"{self.name} failed: {e}. Defaulting to cautious answerable=True for system resilience.")
            return {"status": "answerable", "reason": "Fallback due to safety guard error"}
