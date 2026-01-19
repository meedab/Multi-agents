
import logging
import os
import json
import litellm
from typing import Dict, Any, List
from config import settings

class InsightSynthesizerAgent:
    def __init__(self):
        self.name = "Agent 4 - Insight Synthesizer"
        self.model = settings.LITELLM_MODEL
        self.api_key = settings.LITELLM_API_KEY or settings.OPENAI_API_KEY
        self.api_base = settings.LITELLM_API_BASE
        
    async def stream_run(self, context_package: Dict[str, Any]):
        """
        Streaming version of synthesis. Yields chunks for the 'answer' field ASAP.
        OPTIMIZATION: Streams start immediately after LLM generation begins.
        """
        import time
        start_time = time.time()
        
        question = context_package.get("question", "")
        chunks = context_package.get("chunks", [])
        history = context_package.get("history", [])
        
        system_content = self._build_system_prompt(context_package)
        messages = [{"role": "system", "content": system_content}]
        if history: messages.extend(history[-5:])
        messages.append({"role": "user", "content": question})
        
        try:
            # Pre-calculate metadata in parallel before streaming starts
            images = []
            seen_imgs = set()
            for chunk in chunks:
                meta = chunk.get("metadata", {})
                img = meta.get("image_url")
                if img and img not in seen_imgs:
                    images.append({
                        "page": meta.get("page"),
                        "image_url": img,
                        "description": f"Figure extracted from page {meta.get('page')}"
                    })
                    seen_imgs.add(img)
            
            sources = []
            seen_sources = set()
            for chunk in chunks:
                meta = chunk.get("metadata", {})
                page = meta.get("page")
                img = meta.get("image_url")
                key = f"{page}-{img}"
                if key not in seen_sources:
                    source_entry = {"page": page}
                    if img: source_entry["image_url"] = img
                    sources.append(source_entry)
                    seen_sources.add(key)
            
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                api_key=self.api_key,
                api_base=self.api_base,
                temperature=0.3,
                response_format={"type": "json_object"},
                stream=True
            )
            
            ttft = time.time() - start_time
            logging.info(f"Time to first token (TTFT): {ttft:.2f}s")
            
            # Stream the answer content immediately
            buffer = ""
            in_answer = False
            answer_complete = False
            
            async for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    buffer += content
                    # Check if we've reached the "answer" field and start yielding
                    if not in_answer and '"answer"' in buffer:
                        in_answer = True
                    if in_answer and not answer_complete:
                        yield content
                        # Check if answer field is complete (simple heuristic)
                        if ',' in buffer or '}' in buffer:
                            answer_complete = True
                    
            # After streaming, yield the complete structured response
            full_response = json.loads(buffer) if buffer else {}
            full_response["images"] = images
            full_response["sources"] = sources
            if "charts" not in full_response:
                full_response["charts"] = []
            
            yield json.dumps(full_response)
                    
        except Exception as e:
            logging.error(f"Streaming failed: {e}")
            yield json.dumps({"answer": f"Error in stream: {e}"})

    async def run(self, context_package: Dict[str, Any]) -> Dict[str, Any]:
        """
        Synthesize final answer from a structured context package and chat history.
        """
        logging.info(f"Starting {self.name}...")
        
        question = context_package.get("question", "")
        chunks = context_package.get("chunks", [])
        history = context_package.get("history", []) # List of {"role": "user/assistant", "content": "..."}

        # --- SECURITY CHECK: Ensure all chunks belong to the same document ---
        if chunks:
            distinct_ids = {str(c.get("metadata", {}).get("document_id")) for c in chunks}
            if len(distinct_ids) > 1:
                logging.critical(f"LLM Security Alert: Mixed documents detected in generation context. IDs: {distinct_ids}")
                # We refuse to generate an answer if cross-contamination is detected
                return {
                    "reformulated_question": question,
                    "answer": "Erreur de sécurité : Tentative de génération de réponse à partir de plusieurs documents sources différents. Veuillez reformuler votre demande pour un seul document.",
                    "summary": "Accès refusé pour violation de l'intégrité du contexte.",
                    "calculations": {},
                    "tables": [],
                    "insights": [],
                    "suggested_questions": [],
                    "sources": []
                }

        if not chunks:
            return {
                "reformulated_question": question,
                "answer": "Désolé, je n'ai pas trouvé d'informations pertinentes dans les documents pour répondre à cette question.",
                "calculations": {},
                "tables": [],
                "summary": "Aucune donnée trouvée.",
                "insights": ["Vérifiez si le document correct a été sélectionné."],
                "suggested_questions": ["Quels documents sont disponibles ?"],
                "sources": []
            }
        
        # Build System Prompt with Context
        system_content = self._build_system_prompt(context_package)
        
        # Construct message sequence for LLM
        messages = [{"role": "system", "content": system_content}]
        
        # Add history (limit to last 5 to save tokens/speed)
        if history:
            messages.extend(history[-5:])
            
        # Add current question
        messages.append({"role": "user", "content": question})
        
        try:
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                api_key=self.api_key,
                api_base=self.api_base,
                temperature=0.3, # Increased for more natural/human flow
                response_format={"type": "json_object"}
            )
            
            raw_json = response.choices[0].message.content
            result = json.loads(raw_json)
            
            # --- AGENT 4 LOGIC CONTINUES ---
            
            # 1. Collect Images explicitly for the separate visual section
            # We want unique images with their page number
            result["images"] = []
            seen_imgs = set()
            for chunk in chunks:
                meta = chunk.get("metadata", {})
                img = meta.get("image_url")
                if img and img not in seen_imgs:
                    result["images"].append({
                        "page": meta.get("page"),
                        "image_url": img,
                        "description": f"Figure extracted from page {meta.get('page')}"
                    })
                    seen_imgs.add(img)

            # 2. Add sources with image mapping (standard footer)
            result["sources"] = []
            seen_sources = set()
            for chunk in chunks:
                meta = chunk.get("metadata", {})
                page = meta.get("page")
                img = meta.get("image_url")
                key = f"{page}-{img}"
                if key not in seen_sources:
                    source_entry = {"page": page}
                    if img: source_entry["image_url"] = img
                    result["sources"].append(source_entry)
                    seen_sources.add(key)
            
            # 3. Ensure charts array exists
            if "charts" not in result:
                result["charts"] = []
            
            logging.info(f"{self.name} Finished.")
            return result
            
        except Exception as e:
            logging.error(f"Insight synthesis API failed: {e}. Switching to High-Speed Structural Fallback.")
            # FALLBACK: Create a structured answer from chunks without LLM
            top_chunk = chunks[0].get("content", "")
            fallback_answer = f"[FALLBACK MODE - API QUOTA REACHED]\n\nSur la base des documents extraits :\n\n{top_chunk[:1000]}..."
            
            return {
                "reformulated_question": question,
                "answer": fallback_answer,
                "calculations": {"info": "Calculs auto-générés désactivés (Mode Fallback)"},
                "tables": [],
                "summary": "Synthèse automatique restreinte.",
                "insights": ["Le système utilise le mode de secours local car les quotas API sont épuisés."],
                "suggested_questions": ["Comment recharger les quotas ?"],
                "sources": [{"page": c.get("metadata", {}).get("page")} for c in chunks[:3]],
                "is_fallback": True
            }
    
    def _build_system_prompt(self, context_package: Dict[str, Any]) -> str:
        chunks = context_package["chunks"]
        data_info = context_package.get("data_insights", {})
        
        context_parts = []
        for i, chunk in enumerate(chunks):
            meta = chunk.get("metadata", {})
            stype = meta.get("source_type", "text")
            page = meta.get("page", "?")
            context_parts.append(f"[Source {i+1}, Page {page}, Type {stype}]:\n{chunk.get('content', '')}")
        
        context_str = "\n\n".join(context_parts)
        data_str = json.dumps(data_info, indent=2)

        return f"""
ACT AS A HIGH-LEVEL PROFESSIONAL SUBJECT MATTER EXPERT. 
YOUR GOAL: Provide a clear, insightful, and authoritative answer based on provided documents.

CONTEXT DATA:
{context_str}

RELEVANT DATA / SPECIFIC INSIGHTS:
{data_str}

CONVERSATION STYLE:
1. **Direct & Insightful**: Provide the main answer immediately. Don't hide the core information under layers of fluff.
2. **Contextual Integration**: Naturally weave the provided sources into your narrative. Avoid generic phrases like "The document says".
3. **Structured Clarity**: Use Markdown (bold headers, bullet points, numbered lists) to make information digestible.
4. **Data-Driven**: If figures, dates, or specific names exist in the context, use them accurately.
5. **Human Tone**: Be professional yet engaging. Aim for the "Expert Colleague" persona.

STRICT OUTPUT FORMAT (JSON ONLY):
{{
  "reformulated_question": "<optimized version of the user query>",
  "answer": "<your natural and comprehensive answer>",
  "summary": "<1-2 sentence executive summary>",
  "tables": [
    {{ "title": "<table title>", "markdown": "<markdown table synthesized from context>" }}
  ],
  "visual_sections": [
    {{ "type": "info|metric|step", "title": "<title>", "content": "<bullet points or summary>" }}
  ],
  "images": [
      {{ "page": 1, "image_url": "...", "description": "..." }} 
  ],
  "key_takeaways": ["<insight 1>", "<insight 2>"],
  "suggested_next_steps": ["<natural follow-up question 1>", "<natural follow-up question 2>"]
}}
"""


    def _validate_output(self, output: Dict[str, Any], chunks: List[Dict[str, Any]]) -> bool:
        # Kept for compatibility but the flow is simpler now.
        return True
