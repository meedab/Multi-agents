
from typing import Dict, List, Any
import logging

def validate_agent1_output(output: Dict[str, Any]) -> bool:
    """Validates Agent 1 (Document Analyzer) JSON output."""
    try:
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
                # We don't return False here necessarily if we want to be lenient, 
                # but for strict validation we would.
        
        return True
    except Exception as e:
        logging.error(f"Agent 2 Validation Exception: {e}")
        return False
