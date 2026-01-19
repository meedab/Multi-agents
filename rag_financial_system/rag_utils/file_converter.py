
import os
import shutil
import logging
import io
from config import settings
from rag_utils.pdf_utils import clean_text

# Conditional Imports to avoid hard crashes if dependencies missing (though they are installed)
try:
    import docx
except ImportError:
    docx = None

try:
    import pptx
except ImportError:
    pptx = None

try:
    import pandas as pd
except ImportError:
    pd = None

logger = logging.getLogger("FileConverter")

def _get_output_dir(company_name, fiscal_year):
    # Sanitize inputs
    company = "".join([c for c in company_name if c.isalnum() or c in (' ', '_', '-')]).strip()
    year = "".join([c for c in fiscal_year if c.isalnum()]).strip()
    
    output_dir = os.path.join(settings.LOCAL_IMAGE_DIR, f"{company}_{year}")
    os.makedirs(output_dir, exist_ok=True)
    return output_dir

def process_file_generic(file_path, company_name, fiscal_year):
    """
    Router for non-PDF files to adapt them to the PDF pipeline structure.
    Returns: List[Dict] (Page Data structure)
    """
    ext = os.path.splitext(file_path)[1].lower()
    
    logger.info(f"Converting non-PDF file: {file_path} ({ext})")
    
    if ext in ['.docx', '.doc']:
        return process_docx(file_path, company_name, fiscal_year)
    elif ext in ['.pptx', '.ppt']:
        return process_pptx(file_path, company_name, fiscal_year)
    elif ext in ['.xlsx', '.xls', '.csv']:
        return process_xlsx(file_path, company_name, fiscal_year)
    elif ext in ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif']:
        return process_image_file(file_path, company_name, fiscal_year)
    else:
        logger.warning(f"Unsupported file type: {ext}. Returning empty result.")
        return []

def process_docx(file_path, company_name, fiscal_year):
    if not docx: 
        logger.error("python-docx not installed.")
        return []
        
    pages_data = []
    doc = docx.Document(file_path)
    output_dir = _get_output_dir(company_name, fiscal_year)
    
    images_extracted = []
    
    # Extract images via relationships
    # This is a bit internal-ish but standard for python-docx
    for rel in doc.part.rels.values():
        if "image" in rel.reltype:
            try:
                img_bytes = rel.target_part.blob
                content_type = rel.target_part.content_type
                ext = content_type.split('/')[-1] if '/' in content_type else 'png'
                
                if len(img_bytes) < 3000: continue # Skip icons

                filename = f"docx_img_{len(images_extracted)}.{ext}"
                filepath = os.path.join(output_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(img_bytes)
                
                images_extracted.append({
                    "page": 1,
                    "image_path": filepath,
                    "image_type": "embedded_docx"
                })
            except Exception as e:
                logger.warning(f"Failed to extract docx image: {e}")

    # Extract text
    full_text = []
    for para in doc.paragraphs:
        full_text.append(para.text)
    
    for table in doc.tables:
        for row in table.rows:
            try:
                row_text = [cell.text for cell in row.cells]
                full_text.append(" | ".join(row_text))
            except Exception: 
                pass
    
    text_content = clean_text("\n".join(full_text))
    
    # Docx structure: 1 Logical Page
    pages_data.append({
        "page": 1,
        "text": text_content,
        "images": images_extracted
    })
    
    return pages_data

def process_pptx(file_path, company_name, fiscal_year):
    if not pptx:
        logger.error("python-pptx not installed.")
        return []
        
    prs = pptx.Presentation(file_path)
    output_dir = _get_output_dir(company_name, fiscal_year)
    pages_data = []
    
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    
    for i, slide in enumerate(prs.slides):
        page_num = i + 1
        page_text = []
        page_images = []
        
        for shape in slide.shapes:
            # TEXT
            if hasattr(shape, "text") and shape.text:
                page_text.append(shape.text)
            
            # IMAGES
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    image_bytes = shape.image.blob
                    ext = shape.image.ext
                    filename = f"slide_{page_num}_img_{len(page_images)}.{ext}"
                    filepath = os.path.join(output_dir, filename)
                    with open(filepath, "wb") as f: f.write(image_bytes)
                    
                    page_images.append({
                        "page": page_num,
                        "image_path": filepath,
                        "image_type": "slide_image"
                    })
                except Exception as e:
                    logger.warning(f"Failed to extract PPT image: {e}")
        
        pages_data.append({
            "page": page_num,
            "text": clean_text("\n".join(page_text)),
            "images": page_images
        })
        
    return pages_data

def process_xlsx(file_path, company_name, fiscal_year):
    if not pd:
        logger.error("pandas not installed.")
        return []
        
    pages_data = []
    try:
        xls = pd.ExcelFile(file_path)
        for i, sheet_name in enumerate(xls.sheet_names):
            df = pd.read_excel(file_path, sheet_name=sheet_name)
            
            # Simple Text Serialization
            text_buffer = io.StringIO()
            text_buffer.write(f"SHEET: {sheet_name}\n\n")
            # Using to_string or to_markdown if available
            try:
                # Require tabulate for markdown usually, fallback to string
                text_buffer.write(df.to_string())
            except:
                text_buffer.write(str(df))
                
            pages_data.append({
                "page": i + 1,
                "text": clean_text(text_buffer.getvalue()),
                "images": []
            })
    except Exception as e:
        logger.error(f"XLSX processing failed: {e}")
        
    return pages_data

def process_image_file(file_path, company_name, fiscal_year):
    output_dir = _get_output_dir(company_name, fiscal_year)
    
    filename = f"source_upload_{os.path.basename(file_path)}"
    target_path = os.path.join(output_dir, filename)
    
    shutil.copy2(file_path, target_path)
    
    return [{
        "page": 1,
        "text": "", # Empty text triggers OCR in pipeline
        "images": [{
            "page": 1,
            "image_path": target_path,
            "image_type": "source_image"
        }]
    }]
