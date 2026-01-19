from typing import List, Dict
from rag_utils.image_utils import extract_text_from_image
from rag_utils.text_utils import clean_ocr_text


class OCRProcessor:
    def __init__(self, lang: str = 'eng+fra+ara'):
        self.lang = lang
    
    def process_images(self, images_data: List[Dict[str, any]]) -> List[Dict[str, any]]:
        """Process OCR for all images."""
        ocr_results = []
        
        for img_data in images_data:
            image_path = img_data.get('image_path')
            
            if not image_path:
                continue
            
            ocr_result = extract_text_from_image(image_path, self.lang)
            
            cleaned_text = clean_ocr_text(ocr_result['text'])
            
            result = {
                'page_number': img_data.get('page_number'),
                'image_index': img_data.get('image_index', 0),
                'public_url': img_data.get('public_url'),
                'ocr_text': cleaned_text,
                'confidence_score': ocr_result['confidence_score'],
                'confidence_level': ocr_result['confidence_level'],
                'word_count': ocr_result['word_count']
            }
            
            ocr_results.append(result)
        
        return ocr_results
    
    def filter_by_confidence(self, ocr_results: List[Dict[str, any]], min_confidence: str = 'low') -> List[Dict[str, any]]:
        """Filter OCR results by confidence level."""
        confidence_hierarchy = {'low': 0, 'medium': 1, 'high': 2}
        min_level = confidence_hierarchy.get(min_confidence, 0)
        
        return [
            result for result in ocr_results
            if confidence_hierarchy.get(result['confidence_level'], 0) >= min_level
        ]
