import os
try:
    import magic
except ImportError:
    magic = None

import logging
from typing import Dict, Any, Optional
from models.schemas import DocumentContract

logger = logging.getLogger("DocumentRouter")

class DocumentRouter:
    """
    Intelligent Document Router that detects file types, categories, 
    and determines the best processing strategy.
    """
    
    VERSION = "1.0.0"
    
    SUPPORTED_CATEGORIES = [
        "financial_report",
        "invoice",
        "contract",
        "spreadsheet",
        "presentation",
        "generic_document"
    ]

    @staticmethod
    def detect_category(file_name: str, content_sample: bytes = b"") -> str:
        """
        Heuristic-based category detection.
        In a real-world scenario, this could use a small NLP model.
        """
        fn = file_name.lower()
        
        if any(kw in fn for kw in ["rapport", "annual", "financial", "bilan", "exercice"]):
            return "financial_report"
        if any(kw in fn for kw in ["facture", "invoice", "inv-"]):
            return "invoice"
        if any(kw in fn for kw in ["contrat", "contract", "agreement", "avenant"]):
            return "contract"
        if any(kw in fn for kw in ["xls", "xlsx", "csv", "sheet"]):
            return "spreadsheet"
        if any(kw in fn for kw in ["ppt", "pptx", "slide", "pres"]):
            return "presentation"
            
        return "generic_document"

    @staticmethod
    def decide_strategy(file_type: str, category: str) -> str:
        """
        Decides between native, ocr, or hybrid processing.
        """
        if "pdf" in file_type:
            if category == "invoice":
                return "hybrid"  # Invoices often have complex layouts
            return "native"
            
        if any(t in file_type for t in ["excel", "spreadsheet", "csv", "officedocument.spreadsheetml"]):
            return "native"
            
        if any(t in file_type for t in ["word", "officedocument.wordprocessingml"]):
            return "native"
            
        if "image" in file_type:
            return "ocr"
            
        return "native"

    def route(self, file_path: str) -> Dict[str, Any]:
        """
        Analyzes a file and returns routing information.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
            
        file_name = os.path.basename(file_path)
        _, file_extension = os.path.splitext(file_name)
        
        # Detect MIME type
        try:
            import magic
            mime = magic.Magic(mime=True)
            file_type = mime.from_file(file_path)
        except Exception:
            # Fallback to mimetypes
            import mimetypes
            file_type, _ = mimetypes.guess_type(file_path)
            if not file_type:
                file_type = "application/octet-stream"
            
        # Detect category
        with open(file_path, "rb") as f:
            sample = f.read(2048)
        
        category = self.detect_category(file_name, sample)
        strategy = self.decide_strategy(file_type, category)
        
        logger.info(f"Routed {file_name}: type={file_type}, category={category}, strategy={strategy}")
        
        return {
            "file_name": file_name,
            "file_type": file_type,
            "file_extension": file_extension,
            "detected_category": category,
            "processing_strategy": strategy
        }
