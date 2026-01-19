
from typing import Dict, List, Any
import logging

def validate_agent1_output(output: Dict[str, Any]) -> bool:
    """Validates Agent 1 (Document Analyzer) JSON output."""
    try:
        # Check high-level keys
        if "document_info" not in output or "pages" not in output:
            logging.error("Agent 1 Validation Failed: Missing 'document_info' or 'pages' keys.")
            return False
            
        doc_info = output["document_info"]
        required_info = ["document_type", "company_name", "fiscal_year", "total_pages"]
        for key in required_info:
            if key not in doc_info or doc_info[key] is None:
                logging.error(f"Agent 1 Validation Failed: Missing/Null in document_info: {key}")
                return False

        pages = output["pages"]
        if len(pages) == 0:
             logging.error("Agent 1 Validation Failed: No pages extracted.")
             return False
             
        if len(pages) != doc_info["total_pages"]:
             logging.error(f"Agent 1 Validation Failed: Page count mismatch. Info: {doc_info['total_pages']}, Actual: {len(pages)}")
             return False

        for p in pages:
            if "page" not in p or "text" not in p or "images" not in p:
                logging.error(f"Agent 1 Validation Failed: Malformed page object: {p.keys()}")
                return False
            
            if not isinstance(p["text"], str):
                 logging.error(f"Agent 1 Validation Failed: Page text is not a string on page {p['page']}")
                 return False
                 
            if not isinstance(p["images"], list):
                 logging.error(f"Agent 1 Validation Failed: Page images is not a list on page {p['page']}")
                 return False

        return True
    except Exception as e:
        logging.error(f"Agent 1 Validation Exception: {e}")
        return False

def validate_agent2_output(chunk_metadata: Dict[str, Any]) -> bool:
    """Validates Agent 2 (Metadata Intelligence) JSON output per chunk."""
    try:
        required_keys = ["chunk_id", "page", "source"]
        for key in required_keys:
            if key not in chunk_metadata or chunk_metadata[key] is None:
                logging.error(f"Agent 2 Validation Failed: Missing/Null core key: {key}")
                return False
        
        # Check for invented metadata
        # We expect more keys than just the required ones
        if len(chunk_metadata.keys()) <= len(required_keys):
            logging.error("Agent 2 Validation Failed: No invented metadata found.")
            return False
            
        # Check uniqueness/quality
        for k, v in chunk_metadata.items():
            if k not in required_keys:
                if len(str(k)) < 3:
                     logging.error(f"Agent 2 Validation Failed: Metadata key too short: {k}")
                     return False
                if "placeholder" in str(v).lower():
                     logging.error(f"Agent 2 Validation Failed: Placeholder value detected in {k}")
                     return False
                     
        return True
    except Exception as e:
        logging.error(f"Agent 2 Validation Exception: {e}")
        return False

def validate_agent3_output(result: Dict[str, Any]) -> bool:
    """Validates Agent 3 (Embedding & Insertion) output."""
    try:
        required_keys = ["inserted", "failed", "errors"]
        for key in required_keys:
            if key not in result:
                 logging.error(f"Agent 3 Validation Failed: Missing key {key}")
                 return False
        
        if not isinstance(result["inserted"], int):
             logging.error("Agent 3 Validation Failed: 'inserted' is not an int")
             return False
             
        if not isinstance(result["failed"], int):
             logging.error("Agent 3 Validation Failed: 'failed' is not an int")
             return False
             
        if not isinstance(result["errors"], list):
             logging.error("Agent 3 Validation Failed: 'errors' is not a list")
             return False
             
        return True
    except Exception as e:
        logging.error(f"Agent 3 Validation Exception: {e}")
        return False
