
import re

def clean_text(text: str) -> str:
    """Normalize text for embedding."""
    # Remove extra whitespaces
    text = re.sub(r'\s+', ' ', text)
    # Remove replacement characters
    text = text.replace('\ufffd', '')
    return text.strip()

def count_tokens(text: str) -> int:
    """Approximate token count (rule of thumb)."""
    # ~4 chars per token
    return len(text) // 4

def is_valid_chunk(text: str, min_words: int = 10) -> bool:
    """Check if chunk has meaningful content."""
    if not text:
        return False
    words = text.split()
    return len(words) >= min_words
