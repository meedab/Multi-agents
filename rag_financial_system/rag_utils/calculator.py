
import re
from typing import List, Dict, Any, Optional

class FinancialCalculator:
    """
    Local calculation engine to extract numbers and perform math.
    """
    def __init__(self):
        # Regex for financial numbers (handles spaces as thousands separators like 5 071 093)
        self.num_pattern = r"(-?\d+(?:[\s,.]\d{3})*(?:[.,]\d+)?)"

    async def extract_and_calculate(self, intent: Dict[str, Any], chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Main entry point for local calculations.
        """
        if not intent.get("requires_calculation"):
            return {}

        results = {
            "computed": False,
            "values": {},
            "explanation": ""
        }

        # Combine all chunk text for searching
        full_text = "\n".join([c.get("content", "") for c in chunks])
        
        # Look for specific patterns based on intent
        q_lower = intent["reformulated_question"].lower()
        
        if "somme" in q_lower or "total" in q_lower:
            return self._calculate_sum(full_text)
        
        if "variation" in q_lower or "croissance" in q_lower:
            return self._calculate_growth(full_text)
            
        if "marge" in q_lower or "pourcentage" in q_lower:
            return self._calculate_ratio(full_text)

        return results

    def _parse_number(self, text: str) -> Optional[float]:
        if not text: return None
        # Remove spaces, handle commas as dots
        cleaned = text.replace(" ", "").replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None

    def _calculate_sum(self, text: str) -> Dict[str, Any]:
        # Very basic sum: find all numbers in a likely table-like structure
        # In a real system, we'd look for specific labels.
        # For now, let's extract all numbers and if there are many, we might not sum them randomly.
        # This is a placeholder for more advanced heuristic-based extraction.
        numbers = re.findall(self.num_pattern, text)
        values = [self._parse_number(n) for n in numbers if self._parse_number(n) is not None]
        
        # Basic heuristic: if we find 2 or 3 numbers, maybe the user wants the sum?
        # This is risky without better labeling. 
        # Better: explain what we found.
        return {
            "computed": False, # Setting to false for now as pure heuristic sum is dangerous
            "extracted_numbers": values[:10],
            "explanation": "Extracted potential values from the context."
        }

    def _calculate_growth(self, text: str) -> Dict[str, Any]:
        # Look for "2025" and "2024" values
        # e.g. "5071093 3542 565"
        # We need to find pairs of values.
        # This is a placeholder for specific growth calculation logic.
        return {
            "computed": False,
            "explanation": "Growth calculation requires identified base and target values."
        }

    def _calculate_ratio(self, text: str) -> Dict[str, Any]:
        return {
            "computed": False,
            "explanation": "Ratio calculation requires identified numerator and denominator."
        }
