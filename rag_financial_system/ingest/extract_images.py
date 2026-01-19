import os
from typing import List, Dict
from pathlib import Path
from supabase import create_client, Client
from config import settings
from rag_utils.pdf_utils import extract_images_from_pdf, pdf_to_images, is_scanned_pdf
from rag_utils.image_utils import validate_image


class ImageExtractor:
    def __init__(self):
        self.supabase: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        self.storage_bucket = settings.SUPABASE_STORAGE_BUCKET
        self.local_image_dir = settings.LOCAL_IMAGE_DIR
        
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self):
        """Ensure storage bucket exists."""
        try:
            buckets = self.supabase.storage.list_buckets()
            bucket_names = [b.name for b in buckets]
            
            if self.storage_bucket not in bucket_names:
                self.supabase.storage.create_bucket(self.storage_bucket, options={"public": True})
        except Exception as e:
            print(f"Bucket setup: {e}")
    
    def extract_and_upload(self, pdf_path: str, document_id: str) -> List[Dict[str, any]]:
        """Extract images from PDF and upload to Supabase."""
        output_dir = Path(self.local_image_dir) / document_id
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if is_scanned_pdf(pdf_path):
            images = pdf_to_images(pdf_path, str(output_dir))
        else:
            images = extract_images_from_pdf(pdf_path, str(output_dir))
        
        uploaded_images = []
        
        for img_data in images:
            image_path = img_data['image_path']
            
            if not validate_image(image_path):
                continue
            
            public_url = self._upload_to_supabase(image_path, document_id)
            
            if public_url:
                img_data['public_url'] = public_url
                uploaded_images.append(img_data)
        
        return uploaded_images
    
    def _upload_to_supabase(self, image_path: str, document_id: str) -> str:
        """Upload image to Supabase storage."""
        try:
            file_name = Path(image_path).name
            storage_path = f"{document_id}/{file_name}"
            
            with open(image_path, 'rb') as f:
                self.supabase.storage.from_(self.storage_bucket).upload(
                    storage_path,
                    f,
                    file_options={"content-type": "image/png"}
                )
            
            public_url = self.supabase.storage.from_(self.storage_bucket).get_public_url(storage_path)
            
            return public_url
        
        except Exception as e:
            print(f"Upload error for {image_path}: {e}")
            return None
