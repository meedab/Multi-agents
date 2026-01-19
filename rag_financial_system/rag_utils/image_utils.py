
import os
import io
import pytesseract
from PIL import Image
from config import settings
import logging

# Configure Tesseract
if settings.TESSERACT_PATH:
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_PATH

def extract_text_from_image(image_bytes: bytes, lang: str = 'fra+ara') -> str:
    """Extract text from image bytes using OCR."""
    try:
        image = Image.open(io.BytesIO(image_bytes))
        
        # Set tessdata config if available
        config = ""
        if settings.TESSDATA_DIR:
             config = f'--tessdata-dir "{settings.TESSDATA_DIR}"'
             
        text = pytesseract.image_to_string(image, lang=lang, config=config)
        return text.strip()
    except Exception as e:
        logging.error(f"OCR Failed: {e}")
        return ""

def save_image(image_bytes: bytes, page_num: int, img_index: int, company: str, year: str) -> str:
    """Save image to local directory and return path."""
    try:
        subdir = f"{company}_{year}"
        out_dir = os.path.join(settings.LOCAL_IMAGE_DIR, subdir)
        os.makedirs(out_dir, exist_ok=True)
        
        filename = f"page_{page_num}_img_{img_index}.jpeg"
        path = os.path.join(out_dir, filename)
        
        image = Image.open(io.BytesIO(image_bytes))
        # Convert to RGB if necessary
        if image.mode != "RGB":
            image = image.convert("RGB")
            
        image.save(path, format="JPEG")
        return path
    except Exception as e:
        logging.error(f"Image Save Failed: {e}")
        return ""
