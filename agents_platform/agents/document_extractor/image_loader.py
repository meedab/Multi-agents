import logging
import uuid
from typing import Dict, Any, List
try:
    import pytesseract
    from PIL import Image
except ImportError:
    pytesseract = None
    Image = None

logger = logging.getLogger("ImageLoader")

def load_image(file_path: str) -> Dict[str, Any]:
    """
    Loads an image file (JPG, PNG, TIFF) and extracts text via OCR.
    """
    if not pytesseract or not Image:
        raise ImportError("pillow and pytesseract are required for image loading")
        
    try:
        image = Image.open(file_path)
        text = pytesseract.image_to_string(image)
        
        # We treat a single image as a single page document
        return {
            "document_id": str(uuid.uuid4()),
            "source_type": "image",
            "units": [
                {
                    "unit_id": str(uuid.uuid4()),
                    "unit_type": "page",
                    "title": None,
                    "text_blocks": [text.strip()] if text.strip() else [],
                    "tables": [],
                    "images": [
                        {
                           "image_path": file_path,
                           "image_type": "scanned_document"
                        }
                    ]
                }
            ]
        }
    except Exception as e:
        logger.error(f"Error processing image {file_path}: {e}")
        raise RuntimeError(f"Failed to process image: {e}")
