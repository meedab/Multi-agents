import logging
import os
import sys

# Path fixes
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(os.path.dirname(current_dir))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)
platform_dir = os.path.join(parent_dir, "agents_platform")
if platform_dir not in sys.path:
    sys.path.append(platform_dir)
from typing import Dict, Any
from rag_utils.pdf_utils import process_pdf_with_images
from rag_utils.validators import validate_agent1_output

# Optional remote extractor client
try:
    from agents_client import document_extractor as remote_document_extractor
except Exception:
    remote_document_extractor = None

class DocumentAnalyzerAgent:
    def __init__(self):
        self.name = "Agent 1 - Document Analyzer"
        
    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        logging.info(f"Starting {self.name}...")
        
        pdf_path = input_data.get("pdf_path")
        company = input_data.get("company_name", "Unknown")
        year = input_data.get("fiscal_year", "Unknown")
        correlation_id = input_data.get("correlation_id", "internal")
        
        if not pdf_path or not os.path.exists(pdf_path):
            raise ValueError(f"Missing or invalid file path: {pdf_path}")

        # Import the advanced engine from agents_platform
        try:
            from agents_platform.agents.document_extractor.service import agent_v2
            from fastapi import UploadFile
            import mimetypes
            from io import BytesIO
            
            # Create a mock UploadFile for the agent
            with open(pdf_path, "rb") as f:
                content = f.read()
                
            mock_file = UploadFile(
                filename=os.path.basename(pdf_path),
                file=BytesIO(content)
            )
            
            logging.info(f"Delegating processing to Advanced Engine (AgentV2)...")
            # We call the process method which handles extraction + LLM metadata + summary
            response = await agent_v2.process(
                file=mock_file,
                bucketname=None, # Asset upload handled by worker steps later
                token=None,
                lite_llm_api_key=None,
                lite_llm_model=None,
                correlation_id=correlation_id
            )
            
            doc_contract = response.document
            summary = response.summary
            
            # Map DocumentContract back to the format expected by the RAG workers
            pages = []
            for idx, p in enumerate(doc_contract.pages):
                pages.append({
                    "page": idx + 1,
                    "text": "\n".join(p.text_blocks),
                    "images": [img.dict() for img in p.images],
                    "tables": [t.dict() for t in p.tables]
                })
                
            output = {
                "document_info": {
                    "document_type": doc_contract.detected_category,
                    "company_name": company,
                    "fiscal_year": year,
                    "total_pages": len(pages),
                    "document_id": doc_contract.document_id
                },
                "global_metadata": doc_contract.global_metadata.dict() if doc_contract.global_metadata else {},
                "summary": summary.dict() if summary else {},
                "pages": pages
            }
            
            logging.info(f"Advanced Extraction successful. Strategy: {doc_contract.detected_category}")
            return output

        except Exception as e:
            logging.error(f"Advanced engine failed: {e}. Falling back to basic PDF processing.")
            # Fallback to the original PDF-only processing if the advanced engine fails
            from rag_utils.pdf_utils import process_pdf_with_images
            pages = process_pdf_with_images(pdf_path, company, year)
            
            return {
                "document_info": {
                    "document_type": "rapport_financier_annuel",
                    "company_name": company,
                    "fiscal_year": year,
                    "total_pages": len(pages)
                },
                "pages": pages
            }


