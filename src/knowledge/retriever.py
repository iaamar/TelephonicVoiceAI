"""
Knowledge retriever - queries vector store and formats context for LLM.
"""

import logging
from typing import List, Dict, Optional
from functools import lru_cache
import hashlib

from .vector_store import vector_store


logger = logging.getLogger(__name__)


class KnowledgeRetriever:
    """
    Retrieves relevant knowledge from vector store for RAG.
    Formats context for LLM consumption with caching for speed.
    """
    
    def __init__(
        self,
        min_relevance_score: float = 0.4,  # Higher threshold for speed (was 0.3)
        max_context_length: int = 600  # Reduced for speed (was 1000)
    ):
        """
        Initialize knowledge retriever.
        
        Args:
            min_relevance_score: Minimum similarity score to include (0-1)
            max_context_length: Maximum characters of context to return
        """
        self.vector_store = vector_store
        self.min_relevance_score = min_relevance_score
        self.max_context_length = max_context_length
        self._cache = {}  # Simple cache for recent queries
        self._cache_size = 100  # Larger cache (was 50)
        
        logger.info("KnowledgeRetriever initialized with caching")
    
    def retrieve(
        self,
        query: str,
        n_results: int = 3,
        category: Optional[str] = None
    ) -> List[Dict]:
        """
        Retrieve relevant documents for a query with caching.
        
        Args:
            query: User's question
            n_results: Number of results to retrieve
            category: Optional category filter
        
        Returns:
            List of relevant documents with scores
        """
        try:
            # Check cache first
            cache_key = f"{query}_{n_results}_{category}"
            if cache_key in self._cache:
                logger.debug(f"Cache hit for query: '{query[:50]}...'")
                return self._cache[cache_key]
            
            # Build metadata filter
            where = {"category": category} if category else None
            
            # Search vector store
            results = self.vector_store.search(
                query=query,
                n_results=n_results,
                where=where
            )
            
            # Filter by relevance score and format
            relevant_docs = []
            
            for i, (doc, distance, metadata) in enumerate(zip(
                results['documents'],
                results['distances'],
                results['metadatas']
            )):
                # Convert distance to similarity score (lower distance = higher similarity)
                # ChromaDB uses L2 distance by default
                similarity = 1 / (1 + distance)
                
                if similarity >= self.min_relevance_score:
                    relevant_docs.append({
                        "text": doc,
                        "similarity": similarity,
                        "metadata": metadata,
                        "rank": i + 1
                    })
            
            logger.info(
                f"Retrieved {len(relevant_docs)}/{n_results} relevant docs for: '{query[:50]}...'"
            )
            
            # Cache the results (limit cache size)
            if len(self._cache) >= self._cache_size:
                # Remove oldest entry
                self._cache.pop(next(iter(self._cache)))
            self._cache[cache_key] = relevant_docs
            
            return relevant_docs
            
        except Exception as e:
            logger.error(f"Error retrieving knowledge: {e}", exc_info=True)
            return []
    
    def format_context(self, documents: List[Dict]) -> str:
        """
        Format retrieved documents into context string for LLM.
        
        Args:
            documents: List of document dicts from retrieve()
        
        Returns:
            Formatted context string
        """
        if not documents:
            return ""
        
        context_parts = ["Here is relevant information from our knowledge base:\n"]
        
        total_length = 0
        
        for doc in documents:
            text = doc['text']
            category = doc['metadata'].get('category', 'general')
            
            # Add document with formatting
            doc_text = f"\n[{category.upper()}]\n{text}\n"
            
            # Check length limit
            if total_length + len(doc_text) > self.max_context_length:
                break
            
            context_parts.append(doc_text)
            total_length += len(doc_text)
        
        context = "".join(context_parts)
        
        logger.debug(f"Formatted context: {len(context)} chars from {len(documents)} docs")
        
        return context
    
    def retrieve_and_format(
        self,
        query: str,
        n_results: int = 3,
        category: Optional[str] = None
    ) -> str:
        """
        Retrieve documents and format as context in one step.
        
        Args:
            query: User's question
            n_results: Number of results
            category: Optional category filter
        
        Returns:
            Formatted context string ready for LLM
        """
        docs = self.retrieve(query, n_results, category)
        return self.format_context(docs)
    
    def should_use_knowledge_base(self, query: str) -> bool:
        """
        Determine if query requires knowledge base lookup.
        Simple heuristic based on keywords.
        
        Args:
            query: User's question
        
        Returns:
            True if knowledge base should be queried
        """
        # Keywords that suggest knowledge base query
        kb_keywords = [
            "product", "price", "cost", "buy", "purchase", "order",
            "shipping", "delivery", "return", "refund", "policy",
            "warranty", "guarantee", "available", "stock",
            "feature", "specification", "size", "color",
            "discount", "sale", "offer", "promotion",
            "payment", "card", "checkout", "cart",
            "what is", "how much", "do you have", "tell me about"
        ]
        
        query_lower = query.lower()
        
        for keyword in kb_keywords:
            if keyword in query_lower:
                return True
        
        return False


# Global instance
knowledge_retriever = KnowledgeRetriever()


