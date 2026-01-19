import os
from typing import Optional


def detect_source_type(file_path: str) -> Optional[str]:
    _, ext = os.path.splitext(file_path.lower())
    if ext in (".pdf",):
        return "pdf"
    if ext in (".xls", ".xlsx"):
        return "excel"
    if ext in (".docx", ".doc"):
        return "word"
    if ext in (".pptx", ".ppt"):
        return "ppt"
    if ext in (".csv",):
        return "csv"
    return None
