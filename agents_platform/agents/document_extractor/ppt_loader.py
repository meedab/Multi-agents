from typing import Dict
from uuid import uuid4
import os
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

def load_ppt(file_path: str) -> Dict:
    prs = Presentation(file_path)
    units = []
    
    base_dir = os.path.dirname(file_path)
    img_dir = os.path.join(base_dir, "extracted_images")
    os.makedirs(img_dir, exist_ok=True)

    for idx, slide in enumerate(prs.slides):
        text_blocks = []
        tables = []
        images = []
        
        for shape in slide.shapes:
            # TEXT
            if hasattr(shape, "text") and shape.text and shape.text.strip():
                text_blocks.append(shape.text)
                
            # TABLES
            if shape.shape_type == MSO_SHAPE_TYPE.TABLE:
                try:
                    rows = []
                    for r in shape.table.rows:
                        # Structure row as dict
                        row_data = {f"col_{i}": c.text_frame.text for i, c in enumerate(r.cells)}
                        rows.append(row_data)
                    tables.append({"table_name": f"slide_{idx+1}_table", "rows": rows})
                except Exception:
                    pass
            
            # IMAGES
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    image_bytes = shape.image.blob
                    ext = shape.image.ext
                    img_name = f"slide_{idx+1}_img_{len(images)}_{uuid4().hex[:8]}.{ext}"
                    filepath = os.path.join(img_dir, img_name)
                    with open(filepath, "wb") as f: f.write(image_bytes)
                    
                    images.append({
                        "image_path": filepath,
                        "image_type": "slide_image"
                    })
                except Exception:
                    pass

        units.append({
            "unit_id": str(uuid4()),
            "unit_type": "slide",
            "title": None,
            "text_blocks": text_blocks,
            "tables": tables,
            "images": images
        })

    return {"document_id": str(uuid4()), "source_type": "ppt", "units": units}
