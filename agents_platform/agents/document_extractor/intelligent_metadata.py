import json
import logging
from typing import Dict, Any, Optional

from core.config import settings

logger = logging.getLogger("IntelligentMetadata")

async def generate_intelligent_metadata(
    doc_text: str,
    summary_text: str,
    detected_category: str,
    file_name: str
) -> Dict[str, Any]:
    """
    Uses LLM to generate advanced intelligent metadata from document content and summary.
    Returns: key_topics, entities, sentiment, document_type_refined, confidence_score
    """
    try:
        prompt = f"""
You are an intelligent document analysis system. Analyze the following document and extract structured metadata.

**Document Information:**
- File Name: {file_name}
- Detected Category: {detected_category}
- Summary: {summary_text}

**Document Content (First 3000 chars):**
{doc_text[:3000]}

**Task:** Extract the following metadata in JSON format:
{{
  "key_topics": ["topic1", "topic2", "topic3"],  // 3-5 main topics/themes
  "entities": {{
    "persons": ["name1", "name2"],  // People mentioned
    "organizations": ["org1", "org2"],  // Companies, institutions
    "locations": ["place1", "place2"],  // Cities, countries
    "dates": ["date1", "date2"]  // Important dates
  }},
  "sentiment": "positive|neutral|negative",  // Overall document sentiment
  "document_type_refined": "invoice|contract|report|presentation|email|memo|other",  // Specific type
  "confidence_score": 0.85  // Your confidence in this analysis (0.0-1.0)
}}

Return ONLY valid JSON. Be precise and concise.
"""

        from litellm import acompletion
        response = await acompletion(
            model=settings.LITELLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
            temperature=0.2,
            response_format={"type": "json_object"}
        )
        
        content = response.choices[0].message.content
        metadata = json.loads(content)
        
        return {
            "key_topics": metadata.get("key_topics", [])[:5],
            "entities": metadata.get("entities", {}),
            "sentiment": metadata.get("sentiment", "neutral"),
            "document_type_refined": metadata.get("document_type_refined", detected_category),
            "confidence_score": float(metadata.get("confidence_score", 0.7))
        }
        
    except Exception as e:
        logger.error(f"Intelligent metadata generation failed: {e}")
        return {
            "key_topics": [],
            "entities": {},
            "sentiment": "neutral",
            "document_type_refined": detected_category,
            "confidence_score": 0.0
        }
