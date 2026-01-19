from typing import Optional, Dict
import litellm
from config import settings
from rag.retriever import FinancialRetriever
from rag.prompt import create_rag_prompt, create_no_context_response


class FinancialQASystem:
    def __init__(self):
        self.api_key = settings.LITELLM_API_KEY or settings.OPENAI_API_KEY
        self.api_base = settings.LITELLM_API_BASE
        self.retriever = FinancialRetriever()
        self.model = settings.LLM_MODEL
        self.temperature = settings.LLM_TEMPERATURE
    
    def answer_question(
        self,
        question: str,
        company_name: Optional[str] = None,
        fiscal_year: Optional[str] = None,
        k: Optional[int] = None
    ) -> Dict[str, any]:
        """Answer a question using RAG."""
        
        retrieved_docs = self.retriever.retrieve(
            query=question,
            company_name=company_name,
            fiscal_year=fiscal_year,
            k=k
        )
        
        if not retrieved_docs:
            return {
                "answer": create_no_context_response(question),
                "sources": [],
                "context_used": False
            }
        
        context = self.retriever.format_context(retrieved_docs)
        citations = self.retriever.get_citations(retrieved_docs)
        
        prompt = create_rag_prompt(question, context, citations)
        
        response = litellm.completion(
            model=self.model,
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=self.temperature,
            api_key=self.api_key,
            api_base=self.api_base
        )
        
        answer = response.choices[0].message.content
        
        return {
            "answer": answer,
            "sources": citations,
            "context_used": True,
            "num_contexts": len(retrieved_docs),
            "metadata": {
                "company_name": company_name,
                "fiscal_year": fiscal_year
            }
        }
    
    def stream_answer(
        self,
        question: str,
        company_name: Optional[str] = None,
        fiscal_year: Optional[str] = None,
        k: Optional[int] = None
    ):
        """Stream answer using RAG."""
        
        retrieved_docs = self.retriever.retrieve(
            query=question,
            company_name=company_name,
            fiscal_year=fiscal_year,
            k=k
        )
        
        if not retrieved_docs:
            yield create_no_context_response(question)
            return
        
        context = self.retriever.format_context(retrieved_docs)
        citations = self.retriever.get_citations(retrieved_docs)
        
        prompt = create_rag_prompt(question, context, citations)
        
        stream = litellm.completion(
            model=self.model,
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=self.temperature,
            stream=True,
            api_key=self.api_key,
            api_base=self.api_base
        )
        
        for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
