"""
Vector store using ChromaDB for knowledge base management.
Stores and retrieves documents for RAG (Retrieval Augmented Generation).
"""

import logging
from typing import List, Dict, Optional
import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from ..config import settings


logger = logging.getLogger(__name__)


class VectorStore:
    """
    Manages ChromaDB vector store for knowledge retrieval.
    Stores documents with embeddings for semantic search.
    """
    
    def __init__(
        self,
        collection_name: str = "knowledge_base",
        persist_directory: str = None
    ):
        """
        Initialize ChromaDB vector store.
        
        Args:
            collection_name: Name of the collection to use
            persist_directory: Directory to persist the database
        """
        self.collection_name = collection_name
        
        # Set persist directory (use absolute path)
        if persist_directory is None:
            import os
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            persist_directory = os.path.join(project_root, "chroma_data")
        
        self.persist_directory = persist_directory
        
        # Initialize ChromaDB client
        try:
            import os
            # Ensure persistence directory exists
            os.makedirs(persist_directory, exist_ok=True)
            
            # Create client with telemetry disabled for performance
            chroma_settings = Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
            
            self.client = chromadb.PersistentClient(
                path=persist_directory,
                settings=chroma_settings
            )
            
            # Use default embedding function (all-MiniLM-L6-v2)
            self.embedding_function = embedding_functions.DefaultEmbeddingFunction()
            
            # Get or create collection
            self.collection = self.client.get_or_create_collection(
                name=collection_name,
                embedding_function=self.embedding_function,
                metadata={"description": "E-commerce knowledge base"}
            )
            
            logger.info(f"ChromaDB initialized: {collection_name} ({self.collection.count()} docs)")
            
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}", exc_info=True)
            raise
    
    def add_document(
        self,
        document: str,
        metadata: Optional[Dict] = None,
        doc_id: Optional[str] = None
    ) -> str:
        """
        Add a single document to the vector store.
        
        Args:
            document: Text content to store
            metadata: Optional metadata (category, source, etc.)
            doc_id: Optional document ID (auto-generated if None)
        
        Returns:
            Document ID
        """
        try:
            if doc_id is None:
                # Generate ID from hash
                import hashlib
                doc_id = hashlib.md5(document.encode()).hexdigest()
            
            self.collection.add(
                documents=[document],
                metadatas=[metadata or {}],
                ids=[doc_id]
            )
            
            logger.info(f"Added document: {doc_id[:8]}... ({len(document)} chars)")
            return doc_id
            
        except Exception as e:
            logger.error(f"Error adding document: {e}", exc_info=True)
            raise
    
    def add_documents(
        self,
        documents: List[str],
        metadatas: Optional[List[Dict]] = None,
        ids: Optional[List[str]] = None
    ) -> List[str]:
        """
        Add multiple documents in batch.
        
        Args:
            documents: List of text contents
            metadatas: Optional list of metadata dicts
            ids: Optional list of document IDs
        
        Returns:
            List of document IDs
        """
        try:
            if ids is None:
                import hashlib
                ids = [hashlib.md5(doc.encode()).hexdigest() for doc in documents]
            
            if metadatas is None:
                metadatas = [{} for _ in documents]
            
            self.collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )
            
            logger.info(f"Added {len(documents)} documents to {self.collection_name}")
            return ids
            
        except Exception as e:
            logger.error(f"Error adding documents: {e}", exc_info=True)
            raise
    
    def search(
        self,
        query: str,
        n_results: int = 3,
        where: Optional[Dict] = None
    ) -> Dict:
        """
        Search for relevant documents using semantic similarity.
        
        Args:
            query: Search query
            n_results: Number of results to return
            where: Optional metadata filter (e.g., {"category": "products"})
        
        Returns:
            Dictionary with documents, distances, and metadata
        """
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where
            )
            
            logger.info(f"Search: '{query[:50]}...' → {len(results['documents'][0])} results")
            
            return {
                "documents": results['documents'][0],
                "distances": results['distances'][0],
                "metadatas": results['metadatas'][0],
                "ids": results['ids'][0]
            }
            
        except Exception as e:
            logger.error(f"Error searching: {e}", exc_info=True)
            return {
                "documents": [],
                "distances": [],
                "metadatas": [],
                "ids": []
            }
    
    def delete_document(self, doc_id: str) -> None:
        """
        Delete a document by ID.
        
        Args:
            doc_id: Document ID to delete
        """
        try:
            self.collection.delete(ids=[doc_id])
            logger.info(f"Deleted document: {doc_id}")
            
        except Exception as e:
            logger.error(f"Error deleting document: {e}", exc_info=True)
    
    def clear_collection(self) -> None:
        """Clear all documents from the collection."""
        try:
            # Delete and recreate collection
            self.client.delete_collection(name=self.collection_name)
            self.collection = self.client.create_collection(
                name=self.collection_name,
                embedding_function=self.embedding_function
            )
            logger.info(f"Cleared collection: {self.collection_name}")
            
        except Exception as e:
            logger.error(f"Error clearing collection: {e}", exc_info=True)
    
    def get_count(self) -> int:
        """Get number of documents in collection."""
        return self.collection.count()
    
    def get_document(self, doc_id: str) -> Optional[Dict]:
        """
        Get a specific document by ID.
        
        Args:
            doc_id: Document ID
        
        Returns:
            Document data or None
        """
        try:
            result = self.collection.get(ids=[doc_id])
            
            if result['documents']:
                return {
                    "id": result['ids'][0],
                    "document": result['documents'][0],
                    "metadata": result['metadatas'][0] if result['metadatas'] else {}
                }
            return None
            
        except Exception as e:
            logger.error(f"Error getting document: {e}")
            return None


# Global instance
vector_store = VectorStore()


