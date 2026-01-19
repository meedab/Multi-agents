from typing import Dict, Any, List, Optional
from rag.retriever import RAGRetriever
from rag.safety_guard import RAGSafetyGuard
from rag.synthesis import synthesize_answer, stream_synthesize_answer
from rag_utils.query_router import QueryRouter
from rag_utils.calculator import FinancialCalculator
from rag_utils.performance import PerformanceTracker, PerformanceMetrics
import logging
import hashlib
import json
import asyncio
import time

class QAPipeline:
    def __init__(self):
        self.retriever = RAGRetriever()
        self.safety_guard = RAGSafetyGuard()
        self.router = QueryRouter()
        self.calculator = FinancialCalculator()
        self._cache = {} 
        self.metrics_history: List[PerformanceMetrics] = []

    async def answer_question_stream(self, question: str, top_k: int = 5, filter_metadata: Dict[str, Any] = None, history: List[Dict[str, str]] = None):
        with PerformanceTracker(question) as metrics:
            intent = self.router.normalize_and_route(question)
            chunks = await self.retriever.retrieve(
                intent["reformulated_question"], 
                top_k=top_k, 
                filter_metadata=filter_metadata
            )
            
            if not chunks:
                yield json.dumps(self._empty_response(intent["reformulated_question"]))
                return

            doc_id = chunks[0].get("metadata", {}).get("document_id")
            
            safety_check, calc_results = await asyncio.gather(
                self.safety_guard.check_consistency(question, doc_id, chunks),
                self.calculator.extract_and_calculate(intent, chunks)
            )
            
            if safety_check.get("status") == "not_answerable":
                yield json.dumps(self._unanswerable_response(intent["reformulated_question"], safety_check.get("reason")))
                return

            context_package = {
                "question": intent["reformulated_question"], 
                "chunks": chunks, 
                "calculations": calc_results, 
                "metadata": filter_metadata, 
                "history": history or []
            }
            
            async for chunk in stream_synthesize_answer(context_package):
                yield chunk

    async def answer_question(self, question: str, top_k: int = 5, filter_metadata: Dict[str, Any] = None, history: List[Dict[str, str]] = None) -> Dict[str, Any]:
        with PerformanceTracker(question) as metrics:
            cache_key = self._get_cache_key(question, filter_metadata, history)
            if cache_key in self._cache:
                return self._cache[cache_key]

            intent = self.router.normalize_and_route(question)
            chunks = await self.retriever.retrieve(
                intent["reformulated_question"], 
                top_k=top_k, 
                filter_metadata=filter_metadata
            )
            
            if not chunks:
                return self._empty_response(intent["reformulated_question"])

            doc_id = chunks[0].get("metadata", {}).get("document_id")
            
            safety_check, calc_results = await asyncio.gather(
                self.safety_guard.check_consistency(question, doc_id, chunks),
                self.calculator.extract_and_calculate(intent, chunks)
            )
            
            if safety_check.get("status") == "not_answerable":
                return self._unanswerable_response(intent["reformulated_question"], safety_check.get("reason"))

            context_package = {
                "question": intent["reformulated_question"],
                "chunks": chunks,
                "calculations": calc_results,
                "metadata": filter_metadata,
                "history": history or []
            }

            result = await synthesize_answer(context_package)
            self._cache[cache_key] = result
            return result

    def get_performance_stats(self) -> Dict[str, Any]:
        """Return aggregated performance statistics."""
        if not self.metrics_history:
            return {"message": "No metrics recorded yet"}
        
        total_time = sum(m.total_ms for m in self.metrics_history)
        avg_time = total_time / len(self.metrics_history)
        
        retrieval_times = [m.retrieval_ms for m in self.metrics_history]
        synthesis_times = [m.synthesis_ms for m in self.metrics_history]
        safety_times = [m.safety_check_ms for m in self.metrics_history]
        
        return {
            "total_queries": len(self.metrics_history),
            "avg_total_time_ms": avg_time,
            "min_total_time_ms": min(m.total_ms for m in self.metrics_history),
            "max_total_time_ms": max(m.total_ms for m in self.metrics_history),
            "avg_retrieval_ms": sum(retrieval_times) / len(retrieval_times),
            "avg_synthesis_ms": sum(synthesis_times) / len(synthesis_times),
            "avg_safety_ms": sum(safety_times) / len(safety_times),
            "avg_chunks_retrieved": sum(m.chunk_count for m in self.metrics_history) / len(self.metrics_history),
            "last_10_queries": [m.to_dict() for m in self.metrics_history[-10:]]
        }

    def _get_cache_key(self, question: str, meta: Optional[Dict[str, Any]], history: List[Dict[str, str]] = None) -> str:
        key_str = f"{question.lower().strip()}_{json.dumps(meta, sort_keys=True)}_{json.dumps(history)}"
        return hashlib.md5(key_str.encode()).hexdigest()

    def _empty_response(self, question: str) -> Dict[str, Any]:
        return {
            "reformulated_question": question,
            "answer": "Désolé, aucune donnée n'a été trouvée dans le contexte actuel pour répondre à cette question.",
            "calculations": {},
            "tables": [],
            "summary": "Pas de données.",
            "insights": [],
            "suggested_questions": [],
            "sources": []
        }

    def _unanswerable_response(self, question: str, reason: str) -> Dict[str, Any]:
        return {
            "reformulated_question": question,
            "answer": "The selected document does not contain information to answer this question.",
            "status_details": reason,
            "calculations": {},
            "tables": [],
            "summary": "Question incompatible avec le document.",
            "insights": [],
            "suggested_questions": ["Peux-tu me montrer les chiffres clés de ce document ?", "Quels sont les thèmes couverts ?"],
            "sources": []
        }
