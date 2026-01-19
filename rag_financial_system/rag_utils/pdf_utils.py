
import os
import fitz
from PIL import Image
import io
import logging
from config import settings

def extract_xobject_images(doc, page, page_number, output_dir):
    """Extract embedded XObject images from a page"""
    images = []
    image_list = page.get_images(full=True)
    
    for img_index, img in enumerate(image_list):
        try:
            xref = img[0]
            base_image = doc.extract_image(xref)
            image_bytes = base_image["image"]
            image_ext = base_image["ext"]
            
            # Filter very small images (likely icons/noise)
            if len(image_bytes) < 2000:
                continue
            
            # Save image
            filename = f"page_{page_number}_xobject_{img_index}.{image_ext}"
            filepath = os.path.join(output_dir, filename)
            
            with open(filepath, "wb") as img_file:
                img_file.write(image_bytes)
            
            images.append({
                "page": page_number,
                "image_path": filepath,
                "image_type": "xobject"
            })
            
        except Exception as e:
            logging.warning(f"Failed to extract xobject image {img_index} from page {page_number}: {e}")
    
    return images

def is_scanned_page(page):
    """Determine if a page is scanned (image-only, no text)"""
    text = page.get_text().strip()
    # Consider page scanned if it has very little text (< 50 chars)
    return len(text) < 50

def has_vector_graphics(page):
    """Detect if page contains vector graphics (charts, tables, drawings)"""
    try:
        drawings = page.get_drawings()
        # If there are many drawing operations, likely contains charts/tables
        return len(drawings) > 10
    except Exception:
        return False

def render_page_as_image(page, page_number, output_dir, reason):
    """Render a page as an image (for scanned pages or vector graphics)"""
    try:
        # Use zoom factor 2.0 for good quality (~200 DPI)
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        
        # Determine filename based on reason
        if reason == "scan":
            filename = f"page_{page_number}_scan.png"
        elif reason == "vector":
            filename = f"page_{page_number}_vector.png"
        else:
            filename = f"page_{page_number}_rendered.png"
        
        filepath = os.path.join(output_dir, filename)
        pix.save(filepath)
        
        return {
            "page": page_number,
            "image_path": filepath,
            "image_type": reason
        }
        
    except Exception as e:
        logging.error(f"Failed to render page {page_number} as image: {e}")
        return None

def process_pdf_with_images(pdf_path, company_name, fiscal_year):
    """
    Main PDF processing logic with comprehensive image extraction.
    Returns pages_data with text and images.
    """
    pages_data = []
    
    try:
        doc = fitz.open(pdf_path)
        
        # Create output directory for images using settings
        output_dir = os.path.join(settings.LOCAL_IMAGE_DIR, f"{company_name}_{fiscal_year}")
        os.makedirs(output_dir, exist_ok=True)
        
        logging.info(f"Processing PDF: {len(doc)} pages")
        
        for page_index, page in enumerate(doc):
            page_number = page_index + 1
            page_images = []
            
            # STEP 1: Extract embedded XObject images
            xobject_images = extract_xobject_images(doc, page, page_number, output_dir)
            page_images.extend(xobject_images)
            
            # STEP 2: Check if page is scanned
            is_scanned = is_scanned_page(page)
            if is_scanned:
                logging.info(f"Page {page_number}: Detected as scanned, rendering full page")
                scan_image = render_page_as_image(page, page_number, output_dir, "scan")
                if scan_image:
                    page_images.append(scan_image)
            
            # STEP 3: Check for vector graphics (charts, tables, diagrams)
            # IMPROVED: Now renders page with vector graphics EVEN if XObject images exist
            # This ensures we capture vector-based charts that aren't embedded as images
            if not is_scanned and has_vector_graphics(page):
                logging.info(f"Page {page_number}: Detected vector graphics (charts/tables), rendering page")
                vector_image = render_page_as_image(page, page_number, output_dir, "vector")
                if vector_image:
                    page_images.append(vector_image)
            
            # Extract text
            page_text = page.get_text()
            page_text = clean_text(page_text)
            
            # Build page data
            pages_data.append({
                "page": page_number,
                "text": page_text,
                "images": page_images
            })
            
            # VALIDATION: Check if images exist
            for img in page_images:
                if not os.path.exists(img["image_path"]):
                    raise RuntimeError(f"Image file does not exist: {img['image_path']}")
        
        doc.close()
        
        # FINAL VALIDATION
        for page_data in pages_data:
            page_num = page_data["page"]
            images = page_data["images"]
            text = page_data["text"]
            
            # If page is scanned (no text), must have at least one image
            if len(text.strip()) < 50 and len(images) == 0:
                raise RuntimeError(f"Page {page_num}: Scanned page but no images extracted")
        
        return pages_data
        
    except Exception as e:
        logging.error(f"PDF processing failed: {e}")
        raise

def clean_text(text):
    """Basic text cleaning"""
    import re
    # Remove excessive whitespace
    text = re.sub(r'\s+', ' ', text)
    # Remove replacement characters
    text = text.replace('\ufffd', '')
    return text.strip()
