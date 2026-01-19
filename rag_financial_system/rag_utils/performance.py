"""
Performance Optimization Utilities for RAG Pipeline
Measures latency at each stage and provides optimization insights.
"""

import time
import logging
import asyncio
from functools import wraps
from typing import Callable, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class PerformanceMetrics:
    """Track timing data for each pipeline stage."""
    question: str
    intent_detection_ms: float = 0.0
    retrieval_ms: float = 0.0
    safety_check_ms: float = 0.0
    calculation_ms: float = 0.0
    synthesis_ms: float = 0.0
    total_ms: float = 0.0
    ttft_ms: float = 0.0  # Time to first token
    chunk_count: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "stages": {
                "intent_detection_ms": self.intent_detection_ms,
                "retrieval_ms": self.retrieval_ms,
                "safety_check_ms": self.safety_check_ms,
                "calculation_ms": self.calculation_ms,
                "synthesis_ms": self.synthesis_ms,
            },
            "total_ms": self.total_ms,
            "ttft_ms": self.ttft_ms,
            "chunk_count": self.chunk_count,
            "timestamp": self.timestamp
        }
    
    def log_summary(self):
        """Log a performance summary."""
        logging.info(
            f"Performance Summary: "
            f"Intent={self.intent_detection_ms:.0f}ms, "
            f"Retrieval={self.retrieval_ms:.0f}ms, "
            f"Safety+Calc={self.safety_check_ms + self.calculation_ms:.0f}ms, "
            f"Synthesis={self.synthesis_ms:.0f}ms, "
            f"Total={self.total_ms:.0f}ms, "
            f"TTFT={self.ttft_ms:.0f}ms, "
            f"Chunks={self.chunk_count}"
        )


class PerformanceTracker:
    """Context manager for tracking pipeline performance."""
    
    def __init__(self, question: str):
        self.question = question
        self.metrics = PerformanceMetrics(question=question)
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self.metrics
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.metrics.total_ms = (time.time() - self.start_time) * 1000
        self.metrics.log_summary()
        return False


def measure_async(stage_name: str):
    """Decorator to measure async function execution time."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start = time.time()
            result = await func(*args, **kwargs)
            elapsed_ms = (time.time() - start) * 1000
            logging.info(f"{stage_name}: {elapsed_ms:.0f}ms")
            return result
        return wrapper
    return decorator


def measure_sync(stage_name: str):
    """Decorator to measure sync function execution time."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            result = func(*args, **kwargs)
            elapsed_ms = (time.time() - start) * 1000
            logging.info(f"{stage_name}: {elapsed_ms:.0f}ms")
            return result
        return wrapper
    return decorator


class PerformanceAwareCache:
    """Simple LRU cache that tracks hit/miss rates."""
    
    def __init__(self, max_size: int = 100):
        self.cache: Dict[str, Any] = {}
        self.max_size = max_size
        self.hits = 0
        self.misses = 0
    
    def get(self, key: str) -> Any:
        if key in self.cache:
            self.hits += 1
            return self.cache[key]
        self.misses += 1
        return None
    
    def put(self, key: str, value: Any):
        if len(self.cache) >= self.max_size:
            # Simple FIFO eviction
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = value
    
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return (self.hits / total * 100) if total > 0 else 0.0
    
    def clear(self):
        self.cache.clear()
        self.hits = 0
        self.misses = 0
    
    def stats(self) -> Dict[str, Any]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate_percent": self.hit_rate(),
            "cache_size": len(self.cache)
        }


async def batch_async_operations(
    operations: List[Callable],
    names: List[str],
    timeout: float = None
) -> Dict[str, Any]:
    """
    Run async operations in parallel with performance tracking.
    
    Args:
        operations: List of async callables
        names: Names for each operation (for logging)
        timeout: Optional timeout for all operations
    
    Returns:
        Dict with results and timing info
    """
    results = {}
    timing = {}
    
    tasks = [op() for op in operations]
    
    try:
        if timeout:
            responses = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=timeout
            )
        else:
            responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        for name, response in zip(names, responses):
            if isinstance(response, Exception):
                logging.error(f"{name} failed: {response}")
                results[name] = None
            else:
                results[name] = response
        
        return results
    except asyncio.TimeoutError:
        logging.error(f"Batch operations timed out after {timeout}s")
        return {name: None for name in names}


def should_skip_reranking(question: str, similarity_scores: List[float]) -> bool:
    """
    Heuristic to skip expensive reranking when not needed.
    
    Args:
        question: User question
        similarity_scores: Initial similarity scores from vector search
    
    Returns:
        True if reranking should be skipped
    """
    # Skip if top result is very clear (high similarity)
    if similarity_scores and similarity_scores[0] > 0.85:
        logging.info("Skipping reranking: Top result has very high similarity")
        return True
    
    # Skip for trivial/short queries
    if len(question.split()) < 3:
        logging.info("Skipping reranking: Query too short")
        return True
    
    # Skip for numeric-only queries (likely precise matches)
    import re
    if len(re.findall(r'\d+', question)) > 3 and len(question.split()) <= 5:
        logging.info("Skipping reranking: Numeric-heavy query")
        return True
    
    return False
