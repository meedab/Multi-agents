import aiohttp
import logging
import asyncio
import json
from typing import Optional, Dict, Any, List
from core.config import settings

logger = logging.getLogger("ExtractorUtils")

async def upload_image_to_external(
    image_path: str,
    bucketname: str,
    token: str,
    original_name: str
) -> Optional[str]:
    """
    Uploads an image to the external API using streaming multipart upload.
    Returns the public URL if successful, or None.
    Does NOT use local disk for multipart composition if possible.
    """
    # Interpolate bucket if present in URL template
    url = settings.UPLOAD_API_URL.format(bucket=bucketname)
    
    # Headers: Use Authorization: Bearer <token> logic? 
    # Or 'token' header? Standard is Bearer.
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json"
    }
    
    retries = settings.UPLOAD_RETRIES
    timeout = settings.UPLOAD_API_TIMEOUT

    for attempt in range(retries):
        try:
            # We use aiohttp for async upload
            async with aiohttp.ClientSession() as session:
                with open(image_path, "rb") as f:
                    data = aiohttp.FormData()
                    # User example does NOT show 'bucket' in body, so we omit it here 
                    # as it is likely in the URL now.
                    # data.add_field("bucket", bucketname) 
                    data.add_field("file", f, filename=original_name, content_type="image/png")
                    
                    async with session.post(url, data=data, headers=headers, timeout=timeout) as resp:
                        if resp.status in [200, 201]:
                            res_json = await resp.json()
                            return res_json.get("url") or res_json.get("secure_url") or res_json.get("file_url")
                        else:
                            resp_text = await resp.text()
                            logger.warning(f"Upload failed (status {resp.status}): {resp_text}")
                            
        except Exception as e:
            logger.warning(f"Upload attempt {attempt+1}/{retries} failed: {e}")
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
    
    return None

async def generate_llm_summary(
    doc_text_snippets: str,
    global_meta: Dict[str, Any],
    api_key: Optional[str] = None,
    model: Optional[str] = None
) -> Dict[str, Any]:
    """
    Generates a structured analytical summary using LiteLLM.
    """
    try:

        
        effective_key = api_key or settings.LITELLM_API_KEY
        effective_model = model or settings.LITELLM_MODEL
        
        if not effective_key:
            return {
                "summary_text": "LLM API Key not configured.", 
                "highlights": [], 
                "recommended_actions": [],
                "model_used": "none"
            }

        prompt = f"""
        Analyze this document (snippets provided):
        Title: {global_meta.get('file_name')}
        Category: {global_meta.get('detected_category')}
        Pages: {global_meta.get('page_count')}
        
        Snippets:
        {doc_text_snippets[:5000]}
        
        Return JSON with:
        {{
            "summary": "Concise 3-4 sentence analytical summary",
            "highlights": ["Bullet point 1", "Bullet point 2"],
            "recommended_actions": ["Action 1", "Action 2"],
            "recommended_next_steps": ["Step 1", "Step 2"],
            "model_used": "{effective_model}",
            "confidence": "high/medium/low"
        }}
        """
        
        from litellm import acompletion
        
        response = await acompletion(
            model=effective_model,
            api_key=effective_key,
            api_base=settings.LITELLM_API_BASE,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        
        content = response.choices[0].message.content
        data = json.loads(content)
        
        return {
            "summary_text": data.get("summary", "No summary generated"),
            "highlights": data.get("highlights", []),
            "recommended_actions": data.get("recommended_actions", []) or data.get("recommended_next_steps", []),
            "model_used": effective_model
        }
        
    except Exception as e:
        logger.error(f"Summary generation failed: {e}")
        return {
            "summary_text": "Summary generation unavailable (Error).",
            "highlights": [],
            "recommended_actions": [],
            "model_used": "fallback"
        }
