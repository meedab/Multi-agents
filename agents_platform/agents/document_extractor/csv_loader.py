"""CSV document loader — converts CSV files to normalized DocumentModel."""

import csv
import uuid
from models.schemas import DocumentModel, UnitModel, TableModel


def load_csv(file_path: str) -> DocumentModel:
    """
    Load a CSV file and return a normalized DocumentModel.
    
    Args:
        file_path: Path to the CSV file
        
    Returns:
        DocumentModel with CSV data as a single unit (table)
    """
    document_id = str(uuid.uuid4())
    
    # Read CSV file
    rows = []
    headers = []
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            rows = list(reader)
    except UnicodeDecodeError:
        # Fallback to latin-1 if UTF-8 fails
        with open(file_path, 'r', encoding='latin-1') as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            rows = list(reader)
    
    # Convert rows to list of dicts
    table_rows = []
    for row in rows:
        if row:  # Skip empty rows
            table_rows.append(dict(row))
    
    # Create table model
    table = TableModel(
        table_name="Data",
        rows=table_rows
    )
    
    # Extract text summary from first few rows (for text_blocks)
    text_blocks = []
    if headers:
        text_blocks.append(f"Columns: {', '.join(headers)}")
    
    for i, row in enumerate(rows[:5]):  # First 5 rows as summary
        if row:
            row_text = " | ".join([f"{k}: {v}" for k, v in row.items() if v])
            text_blocks.append(row_text)
    
    if len(rows) > 5:
        text_blocks.append(f"... and {len(rows) - 5} more rows")
    
    # Create unit
    unit = UnitModel(
        unit_id=str(uuid.uuid4()),
        unit_type="table",
        title="CSV Data",
        text_blocks=text_blocks if text_blocks else ["CSV file with structured data"],
        tables=[table],
        images=[]
    )
    
    return DocumentModel(
        document_id=document_id,
        source_type="csv",
        units=[unit]
    )
