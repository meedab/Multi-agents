import logging
import uuid
from typing import Dict, Any, List
from bs4 import BeautifulSoup
import markdown

logger = logging.getLogger("WebLoader")

def load_html_markdown(file_path: str, file_type: str = "html") -> Dict[str, Any]:
    """
    Loads HTML or Markdown files.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw_content = f.read()
            
        text_content = ""
        title = None
        
        if file_type in ["html", "htm"]:
            soup = BeautifulSoup(raw_content, "html.parser")
            # Remove scripts and styles
            for script in soup(["script", "style"]):
                script.decompose()
            text_content = soup.get_text(separator="\n\n")
            if soup.title:
                title = soup.title.string
                
        elif file_type in ["md", "markdown"]:
            # Convert to HTML then strip tags for clean text, or use raw
            # For extraction, usually we want the raw semantic structure, 
            # but getting pure text is safer for the contract.
            html = markdown.markdown(raw_content)
            soup = BeautifulSoup(html, "html.parser")
            text_content = soup.get_text(separator="\n\n")
            # Heuristic for title
            lines = raw_content.split('\n')
            if lines and lines[0].startswith('# '):
                title = lines[0].replace('# ', '').strip()
                
        else:
            # Plain text
            text_content = raw_content
            
        return {
            "document_id": str(uuid.uuid4()),
            "source_type": file_type,
            "units": [
                {
                    "unit_id": str(uuid.uuid4()),
                    "unit_type": "page",
                    "title": title,
                    "text_blocks": [text_content.strip()],
                    "tables": [],
                    "images": []
                }
            ]
        }

    except Exception as e:
        logger.error(f"Error processing {file_type} file {file_path}: {e}")
        raise RuntimeError(f"Failed to process {file_type}: {e}")
