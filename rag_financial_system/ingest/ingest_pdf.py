from typing import Dict, Optional
from pathlib import Path
from rag_utils.pdf_utils import extract_text_from_pdf
from ingest.extract_images import ImageExtractor
from ingest.ocr_images import OCRProcessor
from ingest.chunking import DocumentChunker
from ingest.embeddings import EmbeddingGenerator
from ingest.supabase_store import SupabaseVectorStore


class PDFIngestionPipeline:
    def __init__(self):
        self.image_extractor = ImageExtractor()
        self.ocr_processor = OCRProcessor()
        self.chunker = DocumentChunker()
        self.embedding_generator = EmbeddingGenerator()
        self.vector_store = SupabaseVectorStore()
    
    def ingest_document(
        self,
        pdf_path: str,
        company_name: str,
        fiscal_year: str,
        document_id: Optional[str] = None
    ) -> Dict[str, any]:
        """Complete ingestion pipeline for a PDF document."""
        
        if not document_id:
            document_id = f"{company_name}_{fiscal_year}".replace(" ", "_")
        
        base_metadata = {
            "document_type": "rapport_financier_annuel",
            "company_name": company_name,
            "fiscal_year": fiscal_year,
            "currency": "MAD",
            "country": "MA"
        }
        
        print(f"Step 1: Extracting text from PDF...")
        pages_data = extract_text_from_pdf(pdf_path)
        
        print(f"Step 2: Extracting and uploading images...")
        images_data = self.image_extractor.extract_and_upload(pdf_path, document_id)
        
        print(f"Step 3: Running OCR on images...")
        ocr_results = self.ocr_processor.process_images(images_data)
        
        print(f"Step 4: Chunking text content...")
        text_chunks = self.chunker.chunk_text_pages(pages_data, base_metadata)
        
        print(f"Step 5: Chunking OCR content...")
        ocr_chunks = self.chunker.chunk_ocr_results(ocr_results, base_metadata)
        
        print(f"Step 6: Merging chunks...")
        all_chunks = self.chunker.merge_chunks(text_chunks, ocr_chunks)
        
        print(f"Step 7: Generating embeddings...")
        chunks_with_embeddings = self.embedding_generator.generate_embeddings(all_chunks)
        
        print(f"Step 8: Storing in vector database...")
        inserted_count = self.vector_store.insert_chunks(chunks_with_embeddings)
        
        return {
            "document_id": document_id,
            "total_pages": len(pages_data),
            "total_images": len(images_data),
            "text_chunks": len(text_chunks),
            "ocr_chunks": len(ocr_chunks),
            "total_chunks_stored": inserted_count,
            "metadata": base_metadata
        }
