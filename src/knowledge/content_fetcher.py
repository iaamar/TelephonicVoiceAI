"""
Content fetcher - downloads and processes content from URLs.
Supports web scraping for knowledge base ingestion.
"""

import logging
import asyncio
from typing import List, Dict, Optional
import httpx
from bs4 import BeautifulSoup
import re


logger = logging.getLogger(__name__)


class ContentFetcher:
    """
    Fetches and processes content from URLs for knowledge base ingestion.
    Supports HTML parsing and text extraction.
    """
    
    def __init__(self, timeout: int = 30):
        """
        Initialize content fetcher.
        
        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
    
    async def fetch_url(self, url: str) -> Optional[str]:
        """
        Fetch content from a URL.
        
        Args:
            url: URL to fetch
        
        Returns:
            HTML content or None on error
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(url, headers=self.headers)
                response.raise_for_status()
                
                logger.info(f"Fetched URL: {url} ({len(response.text)} chars)")
                return response.text
                
        except httpx.HTTPError as e:
            logger.error(f"HTTP error fetching {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error fetching {url}: {e}", exc_info=True)
            return None
    
    def extract_text_from_html(self, html: str) -> str:
        """
        Extract clean text from HTML content.
        
        Args:
            html: HTML content
        
        Returns:
            Cleaned text content
        """
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style", "nav", "footer", "header"]):
                script.decompose()
            
            # Get text
            text = soup.get_text(separator='\n')
            
            # Clean up text
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            # Remove excessive newlines
            text = re.sub(r'\n{3,}', '\n\n', text)
            
            return text.strip()
            
        except Exception as e:
            logger.error(f"Error extracting text from HTML: {e}")
            return ""
    
    def extract_sections_from_html(self, html: str, max_section_length: int = 1000) -> List[Dict]:
        """
        Extract sections from HTML (e.g., help articles, FAQs).
        Attempts to intelligently split content into logical sections.
        
        Args:
            html: HTML content
            max_section_length: Maximum characters per section
        
        Returns:
            List of section dicts with text and metadata
        """
        try:
            soup = BeautifulSoup(html, 'html.parser')
            sections = []
            
            # Remove unwanted elements
            for element in soup(["script", "style", "nav", "footer", "header", "aside"]):
                element.decompose()
            
            # Try to extract title
            title = soup.find('title')
            page_title = title.get_text().strip() if title else "Unknown"
            
            # Look for main content area (common patterns)
            main_content = (
                soup.find('main') or 
                soup.find('article') or 
                soup.find(id=re.compile(r'content|main', re.I)) or
                soup.find(class_=re.compile(r'content|main|body', re.I)) or
                soup.find('body')
            )
            
            if not main_content:
                # Fallback: use entire body
                main_content = soup
            
            # Extract h1, h2, h3 sections
            current_section = None
            current_text = []
            
            for element in main_content.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'ul', 'ol', 'div']):
                if element.name in ['h1', 'h2', 'h3', 'h4']:
                    # Save previous section if exists
                    if current_section and current_text:
                        section_text = '\n'.join(current_text).strip()
                        if section_text and len(section_text) > 50:  # Minimum length
                            sections.append({
                                'title': current_section,
                                'text': section_text,
                                'page_title': page_title
                            })
                    
                    # Start new section
                    current_section = element.get_text().strip()
                    current_text = []
                
                else:
                    # Add content to current section
                    text = element.get_text().strip()
                    if text:
                        current_text.append(text)
            
            # Add last section
            if current_section and current_text:
                section_text = '\n'.join(current_text).strip()
                if section_text and len(section_text) > 50:
                    sections.append({
                        'title': current_section,
                        'text': section_text,
                        'page_title': page_title
                    })
            
            # If no sections found, treat entire content as one section
            if not sections:
                full_text = self.extract_text_from_html(html)
                if full_text and len(full_text) > 100:
                    sections.append({
                        'title': page_title,
                        'text': full_text,
                        'page_title': page_title
                    })
            
            # Split long sections
            final_sections = []
            for section in sections:
                if len(section['text']) > max_section_length:
                    # Split into chunks
                    chunks = self._split_text(section['text'], max_section_length)
                    for i, chunk in enumerate(chunks):
                        final_sections.append({
                            'title': f"{section['title']} (Part {i+1})",
                            'text': chunk,
                            'page_title': section['page_title']
                        })
                else:
                    final_sections.append(section)
            
            logger.info(f"Extracted {len(final_sections)} sections from HTML")
            return final_sections
            
        except Exception as e:
            logger.error(f"Error extracting sections: {e}", exc_info=True)
            return []
    
    def _split_text(self, text: str, max_length: int) -> List[str]:
        """
        Split text into chunks without breaking sentences.
        
        Args:
            text: Text to split
            max_length: Maximum chunk length
        
        Returns:
            List of text chunks
        """
        # Split by sentences (simple approach)
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_length = len(sentence)
            
            if current_length + sentence_length > max_length and current_chunk:
                # Save current chunk and start new one
                chunks.append(' '.join(current_chunk))
                current_chunk = [sentence]
                current_length = sentence_length
            else:
                current_chunk.append(sentence)
                current_length += sentence_length + 1  # +1 for space
        
        # Add remaining chunk
        if current_chunk:
            chunks.append(' '.join(current_chunk))
        
        return chunks
    
    async def fetch_and_process(
        self,
        url: str,
        category: str = "web_content",
        extract_sections: bool = True
    ) -> List[Dict]:
        """
        Fetch URL and process into knowledge base documents.
        
        Args:
            url: URL to fetch
            category: Category for metadata
            extract_sections: Whether to extract sections or use full content
        
        Returns:
            List of document dicts ready for ingestion
        """
        # Fetch content
        html = await self.fetch_url(url)
        if not html:
            return []
        
        documents = []
        
        if extract_sections:
            # Extract sections
            sections = self.extract_sections_from_html(html)
            
            for section in sections:
                doc = {
                    'text': f"{section['title']}\n\n{section['text']}",
                    'metadata': {
                        'category': category,
                        'source': url,
                        'type': 'web_section',
                        'title': section['title'],
                        'page_title': section['page_title']
                    }
                }
                documents.append(doc)
        
        else:
            # Use full content
            text = self.extract_text_from_html(html)
            if text:
                doc = {
                    'text': text,
                    'metadata': {
                        'category': category,
                        'source': url,
                        'type': 'web_page'
                    }
                }
                documents.append(doc)
        
        logger.info(f"Processed {url} → {len(documents)} documents")
        return documents


# Global instance
content_fetcher = ContentFetcher()

