
import re
from typing import Dict, Any

class QueryRouter:
    def __init__(self):
        # Common financial mapping for normalization
        self.mappings = {
            r"\bc\s+koi\b": "What is",
            r"\bca\b": "turnover (chiffre d'affaires)",
            r"\brn\b": "net income (résultat net)",
            r"\bebitda\b": "EBITDA",
            r"\bresultat\b": "résultat",
            r"\bbenefice\b": "bénéfice",
        }

    def normalize_and_route(self, question: str) -> Dict[str, Any]:
        """
        Reformulate the question and detect intent using heuristics.
        """
        normalized = question.lower().strip()
        
        # 1. Basic reformulation (heuristics)
        for pattern, replacement in self.mappings.items():
            normalized = re.sub(pattern, replacement, normalized)
        
        # Capitalize first letter if it looks like a sentence
        if len(normalized) > 0:
            normalized = normalized[0].upper() + normalized[1:]

        # 2. Intent Detection
        is_numeric = bool(re.search(r'\d', normalized)) or any(kw in normalized.lower() for kw in 
            ["combien", "montant", "chiffre", "valeur", "taux", "croissance", "%", "pourcent"])
        
        is_analytical = any(kw in normalized.lower() for kw in 
            ["pourquoi", "comment", "expliquer", "analyse", "comparer", "évolution", "tendance"])
        
        requires_calculation = any(kw in normalized.lower() for kw in 
            ["somme", "total", "variation", "croissance", "marge", "différence", "plus", "moins"])

        requires_table = any(kw in normalized.lower() for kw in 
            ["tableau", "liste", "détail", "répartition", "segmentation"])

        # Determine main type
        if is_analytical:
            q_type = "analytical"
        elif is_numeric or requires_calculation:
            q_type = "numeric"
        elif requires_table:
            q_type = "factual" # or specialized table type
        elif "résumé" in normalized.lower() or "synthese" in normalized.lower():
            q_type = "summary"
        else:
            q_type = "factual"

        return {
            "original_question": question,
            "reformulated_question": normalized,
            "question_type": q_type,
            "requires_calculation": requires_calculation or (q_type == "numeric" and "croissance" in normalized.lower()),
            "requires_table": requires_table,
            "is_numeric": is_numeric
        }
