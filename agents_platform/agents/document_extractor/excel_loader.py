import os
from typing import Dict
from uuid import uuid4
import pandas as pd


def load_excel(file_path: str) -> Dict:
    # Read all sheets
    xls = pd.read_excel(file_path, sheet_name=None, engine="openpyxl")
    units = []
    for sheet_name, df in xls.items():
        text_blocks = []
        # Collect text-like cells
        for col in df.columns:
            # join non-null string cells
            vals = df[col].dropna().astype(str).tolist()
            if vals:
                text_blocks.append(" ".join(vals))

        tables = []
        try:
            rows = df.fillna("").to_dict(orient="records")
            tables.append({"table_name": sheet_name, "rows": rows})
        except Exception:
            pass

        units.append({
            "unit_id": str(uuid4()),
            "unit_type": "sheet",
            "title": sheet_name,
            "text_blocks": text_blocks,
            "tables": tables,
            "images": []
        })

    return {"document_id": str(uuid4()), "source_type": "excel", "units": units}
