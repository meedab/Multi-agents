from typing import List, Dict
from langchain_text_splitters import RecursiveCharacterTextSplitter
from config import settings
from rag_utils.text_utils import count_tokens, is_valid_chunk, clean_text


class DocumentChunker:
    def __init__(self):
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.TEXT_CHUNK_SIZE,
            chunk_overlap=settings.TEXT_CHUNK_OVERLAP,
            length_function=count_tokens,
            separators=["\n\n", "\n", ". ", " ", ""]
        )
        
        self.ocr_splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.OCR_CHUNK_SIZE,
            chunk_overlap=settings.OCR_CHUNK_OVERLAP,
            length_function=count_tokens,
            separators=["\n\n", "\n", ". ", " ", ""]
        )
    
    def chunk_text_pages(self, pages_data: List[Dict[str, any]], base_metadata: Dict[str, any]) -> List[Dict[str, any]]:
        """Chunk text from PDF pages."""
        chunks = []
        
        for page_data in pages_data:
            text = clean_text(page_data['text'])
            
            if not text or len(text.split()) < 10:
                continue
            
            page_chunks = self.text_splitter.split_text(text)
            
            for idx, chunk_text in enumerate(page_chunks):
                if not is_valid_chunk(chunk_text):
                    continue
                
                metadata = {
                    **base_metadata,
                    "source_type": "text",
                    "page": page_data['page_number'],
                    "chunk_index": idx,
                    "image_url": None
                }
                
                chunks.append({
                    'content': chunk_text,
                    'metadata': metadata
                })
        
        return chunks
    
    def chunk_ocr_results(self, ocr_results: List[Dict[str, any]], base_metadata: Dict[str, any]) -> List[Dict[str, any]]:
        """Chunk OCR text from images."""
        chunks = []
        
        for ocr_data in ocr_results:
            text = ocr_data['ocr_text']
            
            if not text or len(text.split()) < 5:
                continue
            
            ocr_chunks = self.ocr_splitter.split_text(text)
            
            for idx, chunk_text in enumerate(ocr_chunks):
                if not is_valid_chunk(chunk_text, min_words=5):
                    continue
                
                metadata = {
                    **base_metadata,
                    "source_type": "image",
                    "page": ocr_data['page_number'],
                    "chunk_index": idx,
                    "image_url": ocr_data.get('public_url'),
                    "confidence": ocr_data['confidence_level']
                }
                
                chunks.append({
                    'content': chunk_text,
                    'metadata': metadata
                })
        
        return chunks
    
    def merge_chunks(self, text_chunks: List[Dict[str, any]], ocr_chunks: List[Dict[str, any]]) -> List[Dict[str, any]]:
        """Merge and deduplicate chunks."""
        all_chunks = text_chunks + ocr_chunks
        
        return all_chunks
