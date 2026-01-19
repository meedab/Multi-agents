from fastapi import APIRouter
from models.schemas import InsightRequest, BaseAgentResponse
from utils.agent_base import AgentBase
from typing import Dict, Any, List, Optional
from collections import Counter
import re
import uuid

router = APIRouter()

class InsightSynthesizerAgent(AgentBase):
    def __init__(self):
        super().__init__(name="InsightSynthesizerAgent", version="1.3.0")
        self.vision_enabled = True 
        try:
            from litellm import completion
            self.completion = completion
        except ImportError:
            self.vision_enabled = False

    def generate_image_caption(self, image_path: str) -> str:
        """
        Uses configured VLM (e.g., gpt-4o-mini) to describe images.
        """
        if not self.vision_enabled or not image_path:
            return "Visual analysis unavailable."
            
        try:
            # Simple conversion to base64 if needed, 
            # but litellm supports image_url or encoded frames.
            # Assuming file path accessibility. 
            # For simplicity, we return a mock if actual file reading/encoding is complex 
            # without base64 utils, but here is the logic:
            
            import base64
            with open(image_path, "rb") as image_file:
                 encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            
            response = self.completion(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Describe this image in detail for a financial report analysis."},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded_string}"}}
                        ]
                    }
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            self.logger.warning(f"VLM Analysis failed: {e}")
            return "Image analysis failed."

    def _analyze_cross_chunk(self, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Performs cross-referencing and thematic analysis across all chunks."""
        all_content = " ".join([c.get("content", "") for c in chunks])
        
        # Word frequency for theme detection
        words = re.findall(r'\b[A-Za-z]{4,}\b', all_content.lower())
        word_freq = Counter(words)
        themes = [word for word, count in word_freq.most_common(5)]
        
        # Extract figures and key statements
        figures = re.findall(r'\b\d+[\d,\.]*[%mMbB]?\b', all_content)
        
        return {
            "primary_themes": themes,
            "detected_figures": list(set(figures))[:15],
            "chunk_density": len(all_content) / max(len(chunks), 1)
        }

    def synthesize(self, question: str, chunks: List[Dict[str, Any]], correlation_id: Optional[str] = None) -> Dict[str, Any]:
        if not chunks:
            return {
                "answer": "Insufficient data retrieved to provide a synthesis.",
                "insights": ["No source material available."],
                "themes": []
            }

        cross_analysis = self._analyze_cross_chunk(chunks)
        
        # Build synthesis based on themes and figures
        insights = []
        if cross_analysis["primary_themes"]:
            insights.append(f"Content revolves around: {', '.join(cross_analysis['primary_themes'])}")
        
        if len(cross_analysis["detected_figures"]) > 5:
            insights.append("High density of quantitative data detected. Figures should be cross-verified with tables.")

        # Construct a 'Synthesized Answer' (Simplified heuristic for the demo/fallback)
        # In a real system, this would call an LLM with specific synthesis prompts.
        best_chunks = sorted(chunks, key=lambda x: len(x.get("content", "")), reverse=True)[:3]
        summary_points = []
        for c in best_chunks:
            text = c.get("content", "").strip()
            first_sentence = text.split('.')[0]
            if len(first_sentence) > 30:
                summary_points.append(first_sentence.strip())

        synthesis = ". ".join(summary_points)
        
        return {
            "question": question,
            "synthesized_answer": synthesis,
            "insights": insights,
            "themes": cross_analysis["primary_themes"],
            "analysis_metadata": {
                "source_count": len(chunks),
                "quantitative_density": len(cross_analysis["detected_figures"]) / max(len(chunks), 1)
            }
        }

agent = InsightSynthesizerAgent()

@router.post("/agents/insight-synthesizer")
async def insight_synthesizer(req: InsightRequest):
    correlation_id = str(uuid.uuid4())
    try:
        result = agent.synthesize(req.question, req.retrieved_chunks or [], correlation_id=correlation_id)
        return agent.create_response(data=result, correlation_id=correlation_id)
    except Exception as e:
        agent.log_error("Synthesis failed", e, correlation_id)
        return agent.create_response(
            data={"answer": "Synthesis error occurred."},
            correlation_id=correlation_id,
            status="error",
            error={"message": str(e), "code": "INSIGHT_ERR"}
        )
