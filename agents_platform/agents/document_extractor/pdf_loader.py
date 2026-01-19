import os
import fitz  # PyMuPDF
from typing import Dict, List
from uuid import uuid4
from PIL import Image
import io
try:
    import pytesseract
except Exception:
    pytesseract = None


def load_pdf(file_path: str, skip_images: bool = False) -> Dict:
    doc = fitz.open(file_path)
    units = []
    base_dir = os.path.dirname(file_path)
    for page_index in range(len(doc)):
        page = doc[page_index]
        text = page.get_text("text")
        images = []
        
        # extract images only if not skipped
        if not skip_images:
            for img_idx, img in enumerate(page.get_images(full=True)):
                xref = img[0]
                pix = fitz.Pixmap(doc, xref)
                if pix.n < 5:
                    img_bytes = pix.tobytes("png")
                else:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                    img_bytes = pix.tobytes("png")
                img_name = f"page_{page_index+1}_img_{img_idx+1}.png"
                img_path = os.path.join(base_dir, img_name)
                with open(img_path, "wb") as f:
                    f.write(img_bytes)
                images.append({"image_path": img_path, "image_type": "image"})

        # OCR fallback if no text
        if (not text or len(text.strip()) == 0) and pytesseract is not None:
            # render page to image
            pix = page.get_pixmap(dpi=200)
            pil = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            ocr_text = pytesseract.image_to_string(pil)
            text = ocr_text

        units.append({
            "unit_id": str(uuid4()),
            "unit_type": "page",
            "title": None,
            "text_blocks": [text.strip()] if text else [],
            "tables": [],
            "images": images
        })

    return {"document_id": str(uuid4()), "source_type": "pdf", "units": units}
