
import re
from typing import Dict, Any

def clean_text(text: str) -> str:
    """
    Nettoie le texte en supprimant les caractères spéciaux,
    espaces multiples et normalisant les sauts de ligne.
    """
    # Supprimer les caractères de contrôle
    text = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', text)
    
    # Normaliser les espaces
    text = re.sub(r'\s+', ' ', text)
    
    # Normaliser les sauts de ligne multiples
    text = re.sub(r'\n\s*\n', '\n\n', text)
    
    return text.strip()

def count_tokens(text: str) -> int:
    """Approximate token count (rule of thumb)."""
    # ~4 chars per token
    return len(text) // 4

def clean_ocr_artifacts(text: str) -> str:
    """
    Nettoie les artefacts OCR communs pour améliorer la qualité du texte.
    Overhead: ~0.2s pour 100 chunks
    """
    if not text:
        return text
    
    # Supprimer les caractères de contrôle et non imprimables
    text = ''.join(char for char in text if char.isprintable() or char in '\n\t ')
    
    # Fusionner les mots cassés par des tirets en fin de ligne
    text = re.sub(r'(\w+)-\s*\n\s*(\w+)', r'\1\2', text)
    
    # Normaliser les espaces multiples
    text = re.sub(r' {2,}', ' ', text)
    
    # Normaliser les sauts de ligne multiples (max 2)
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    # Corriger les espaces avant la ponctuation
    text = re.sub(r'\s+([.,;:!?])', r'\1', text)
    
    return text.strip()

def validate_extraction_quality(text: str) -> Dict[str, Any]:
    """
    Valide la qualité du texte extrait.
    Overhead: ~0.1s pour un document complet
    """
    if not text or len(text) < 10:
        return {
            "quality_score": 0,
            "is_valid": False,
            "issues": ["Texte trop court ou vide"]
        }
    
    issues = []
    score = 100
    
    # Ratio texte/caractères spéciaux
    special_chars = len(re.findall(r'[^\w\s.,;:!?\n-]', text))
    special_chars_ratio = special_chars / len(text) if len(text) > 0 else 0
    
    if special_chars_ratio > 0.3:
        issues.append("Taux élevé de caractères spéciaux (possible OCR de faible qualité)")
        score -= 20
    
    # Détection de mots cassés (fragments trop courts)
    words = text.split()
    if words:
        short_words = sum(1 for word in words if len(word) <= 2)
        short_words_ratio = short_words / len(words)
        
        if short_words_ratio > 0.3:
            issues.append("Nombreux mots très courts (possible fragmentation OCR)")
            score -= 15
    
    # Cohérence des lignes
    lines = text.split('\n')
    if lines:
        empty_lines = sum(1 for line in lines if not line.strip())
        empty_ratio = empty_lines / len(lines)
        
        if empty_ratio > 0.6:
            issues.append("Trop de lignes vides")
            score -= 10
    
    # Vérifier présence de texte alphanumérique
    if not re.search(r'[a-zA-Z0-9]', text):
        issues.append("Absence de contenu alphanumérique")
        score -= 30
    
    return {
        "quality_score": max(0, score),
        "is_valid": score >= 50,
        "issues": issues,
        "metrics": {
            "special_chars_ratio": round(special_chars_ratio, 3),
            "length": len(text),
            "word_count": len(words) if words else 0
        }
    }

def is_valid_chunk(text: str, min_words: int = 10) -> bool:
    """Check if chunk has meaningful content."""
    if not text:
        return False
    words = text.split()
    return len(words) >= min_words

def mask_pii(text: str) -> str:
    """Simple regex-based PII masking for emails and phones."""
    if not text:
        return ""
    # Mask Emails
    text = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', '[EMAIL_REDACTED]', text)
    # Mask Phones (various formats)
    text = re.sub(r'(\+\d{1,3}[- ]?)?\(?\d{3}\)?[- ]?\d{3}[- ]?\d{4}', '[PHONE_REDACTED]', text)
    return text
