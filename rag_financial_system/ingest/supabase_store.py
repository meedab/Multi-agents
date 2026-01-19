from typing import List, Dict, Optional
from supabase import create_client, Client
from config import settings
import json


class SupabaseVectorStore:
    def __init__(self):
        self.supabase: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
        self.table_name = "financial_documents"
    
    def insert_chunks(self, chunks: List[Dict[str, any]]) -> int:
        """Insert chunks into Supabase."""
        records = []
        
        for chunk in chunks:
            record = {
                'content': chunk['content'],
                'metadata': json.dumps(chunk['metadata']),
                'embedding': chunk['embedding']
            }
            records.append(record)
        
        batch_size = 100
        total_inserted = 0
        
        for i in range(0, len(records), batch_size):
            batch = records[i:i + batch_size]
            
            try:
                self.supabase.table(self.table_name).insert(batch).execute()
                total_inserted += len(batch)
            except Exception as e:
                print(f"Batch insert error: {e}")
        
        return total_inserted
    
    def similarity_search(
        self,
        query_embedding: List[float],
        k: int = 5,
        filter_metadata: Optional[Dict[str, any]] = None,
        threshold: float = 0.5
    ) -> List[Dict[str, any]]:
        """Perform similarity search with metadata filtering."""
        filter_json = json.dumps(filter_metadata) if filter_metadata else '{}'
        
        try:
            response = self.supabase.rpc(
                'match_financial_documents',
                {
                    'query_embedding': query_embedding,
                    'match_threshold': threshold,
                    'match_count': k,
                    'filter_metadata': filter_json
                }
            ).execute()
            
            results = []
            for item in response.data:
                metadata = json.loads(item['metadata']) if isinstance(item['metadata'], str) else item['metadata']
                
                results.append({
                    'id': item['id'],
                    'content': item['content'],
                    'metadata': metadata,
                    'similarity': item['similarity']
                })
            
            return results
        
        except Exception as e:
            print(f"Search error: {e}")
            return []
    
    def delete_by_metadata(self, filter_metadata: Dict[str, any]) -> int:
        """Delete documents by metadata filter."""
        try:
            response = self.supabase.table(self.table_name).delete().match(filter_metadata).execute()
            return len(response.data)
        except Exception as e:
            print(f"Delete error: {e}")
            return 0
