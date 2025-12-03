"""
Text file loader for knowledge base.
Supports loading plain text files into the vector store.
"""

import logging
from typing import List, Dict
from pathlib import Path


logger = logging.getLogger(__name__)


class TextLoader:
    """
    Loads text files for knowledge base ingestion.
    """
    
    @staticmethod
    def load_text_file(file_path: str) -> str:
        """
        Load content from a text file.
        
        Args:
            file_path: Path to text file
        
        Returns:
            File content as string
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            logger.info(f"Loaded {len(content)} characters from {file_path}")
            return content
            
        except Exception as e:
            logger.error(f"Error loading file {file_path}: {e}")
            return ""
    
    @staticmethod
    def chunk_by_paragraphs(text: str, max_chunk_size: int = 1000) -> List[str]:
        """
        Split text into chunks by paragraphs.
        
        Args:
            text: Text to chunk
            max_chunk_size: Maximum chunk size
        
        Returns:
            List of text chunks
        """
        # Split by double newlines (paragraphs)
        paragraphs = text.split('\n\n')
        
        chunks = []
        current_chunk = ""
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            
            # If adding this paragraph would exceed max size, save current chunk
            if len(current_chunk) + len(para) > max_chunk_size and current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = para
            else:
                if current_chunk:
                    current_chunk += "\n\n" + para
                else:
                    current_chunk = para
        
        # Add remaining chunk
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
    
    @staticmethod
    def load_and_prepare(
        file_path: str,
        category: str = "text",
        chunk: bool = True,
        max_chunk_size: int = 1000
    ) -> List[Dict]:
        """
        Load text file and prepare for ingestion.
        
        Args:
            file_path: Path to text file
            category: Category for the content
            chunk: Whether to split into chunks
            max_chunk_size: Maximum chunk size
        
        Returns:
            List of (text, metadata) tuples
        """
        content = TextLoader.load_text_file(file_path)
        
        if not content:
            return []
        
        # Chunk if needed
        if chunk:
            chunks = TextLoader.chunk_by_paragraphs(content, max_chunk_size)
        else:
            chunks = [content]
        
        # Create documents with metadata
        documents = []
        file_name = Path(file_path).name
        
        for i, chunk_text in enumerate(chunks):
            metadata = {
                'category': category,
                'type': 'text_file',
                'source_file': file_name,
                'chunk_index': i,
                'total_chunks': len(chunks)
            }
            documents.append((chunk_text, metadata))
        
        logger.info(f"Prepared {len(documents)} chunks from {file_name}")
        return documents


# Global instance
text_loader = TextLoader()

