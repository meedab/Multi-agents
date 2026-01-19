from typing import Dict
from uuid import uuid4
import os
from docx import Document

def load_word(file_path: str) -> Dict:
    doc = Document(file_path)
    units = []
    
    # Extract images via relationships (similar to file_converter.py logic)
    images = []
    base_dir = os.path.dirname(file_path)
    img_dir = os.path.join(base_dir, "extracted_images")
    os.makedirs(img_dir, exist_ok=True)
    
    for rel in doc.part.rels.values():
        if "image" in rel.reltype:
            try:
                img_bytes = rel.target_part.blob
                content_type = rel.target_part.content_type
                ext = content_type.split('/')[-1] if '/' in content_type else 'png'
                
                if len(img_bytes) < 3000: continue # Skip icons

                img_name = f"docx_img_{len(images)}_{uuid4().hex[:8]}.{ext}"
                filepath = os.path.join(img_dir, img_name)
                with open(filepath, "wb") as f:
                    f.write(img_bytes)
                
                images.append({
                    "image_path": filepath,
                    "image_type": "embedded_docx"
                })
            except Exception:
                pass

    # We'll treat whole document as single unit with paragraphs
    text_blocks = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
    
    tables = []
    for tidx, table in enumerate(doc.tables):
        rows = []
        for r in table.rows:
            # Structure row as dict for better compatibility
            row_data = {f"col_{i}": c.text for i, c in enumerate(r.cells)}
            rows.append(row_data)
        tables.append({"table_name": f"table_{tidx+1}", "rows": rows})

    units.append({
        "unit_id": str(uuid4()),
        "unit_type": "page",
        "title": None,
        "text_blocks": text_blocks,
        "tables": tables,
        "images": images
    })

    return {"document_id": str(uuid4()), "source_type": "word", "units": units}
