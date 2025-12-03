"""
Web scraper utility for fetching and parsing content from URLs.
Extracts clean text from HTML pages for knowledge base ingestion.
"""

import logging
import requests
from bs4 import BeautifulSoup
from typing import Optional, List, Dict
from urllib.parse import urlparse


logger = logging.getLogger(__name__)


class WebScraper:
    """
    Scrapes web pages and extracts clean text content.
    """
    
    def __init__(self, timeout: int = 30):
        """
        Initialize web scraper.
        
        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        
    def fetch_url(self, url: str) -> Optional[str]:
        """
        Fetch HTML content from a URL.
        
        Args:
            url: URL to fetch
        
        Returns:
            HTML content or None on error
        """
        try:
            logger.info(f"Fetching URL: {url}")
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            
            logger.info(f"Successfully fetched {len(response.content)} bytes from {url}")
            return response.text
            
        except requests.RequestException as e:
            logger.error(f"Error fetching URL {url}: {e}")
            return None
    
    def extract_text(self, html: str, clean: bool = True) -> str:
        """
        Extract text content from HTML.
        
        Args:
            html: HTML content
            clean: Whether to clean and format the text
        
        Returns:
            Extracted text
        """
        try:
            soup = BeautifulSoup(html, 'lxml')
            
            # Remove script and style elements
            for script in soup(["script", "style", "meta", "link"]):
                script.decompose()
            
            # Get text
            text = soup.get_text(separator='\n')
            
            if clean:
                # Clean up text
                lines = (line.strip() for line in text.splitlines())
                # Break multi-headlines into a line each
                chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                # Drop blank lines
                text = '\n'.join(chunk for chunk in chunks if chunk)
            
            return text
            
        except Exception as e:
            logger.error(f"Error extracting text: {e}")
            return ""
    
    def extract_structured_content(self, html: str) -> Dict:
        """
        Extract structured content from HTML (title, headings, paragraphs).
        
        Args:
            html: HTML content
        
        Returns:
            Dictionary with structured content
        """
        try:
            soup = BeautifulSoup(html, 'lxml')
            
            # Extract title
            title = soup.find('title')
            title_text = title.get_text().strip() if title else ""
            
            # Extract main headings
            headings = []
            for heading in soup.find_all(['h1', 'h2', 'h3']):
                headings.append({
                    'level': heading.name,
                    'text': heading.get_text().strip()
                })
            
            # Extract paragraphs
            paragraphs = []
            for p in soup.find_all('p'):
                text = p.get_text().strip()
                if text and len(text) > 20:  # Filter out very short paragraphs
                    paragraphs.append(text)
            
            # Extract lists
            lists = []
            for ul in soup.find_all(['ul', 'ol']):
                items = [li.get_text().strip() for li in ul.find_all('li')]
                if items:
                    lists.append(items)
            
            return {
                'title': title_text,
                'headings': headings,
                'paragraphs': paragraphs,
                'lists': lists
            }
            
        except Exception as e:
            logger.error(f"Error extracting structured content: {e}")
            return {
                'title': '',
                'headings': [],
                'paragraphs': [],
                'lists': []
            }
    
    def scrape_url(self, url: str, structured: bool = False) -> Optional[Dict]:
        """
        Scrape a URL and return content.
        
        Args:
            url: URL to scrape
            structured: Whether to return structured content or plain text
        
        Returns:
            Dictionary with content and metadata
        """
        html = self.fetch_url(url)
        
        if not html:
            return None
        
        # Parse domain for metadata
        parsed_url = urlparse(url)
        domain = parsed_url.netloc
        
        if structured:
            content = self.extract_structured_content(html)
            text = self._format_structured_content(content)
        else:
            text = self.extract_text(html)
            content = {}
        
        return {
            'url': url,
            'domain': domain,
            'text': text,
            'structured_content': content,
            'length': len(text)
        }
    
    def _format_structured_content(self, content: Dict) -> str:
        """
        Format structured content into readable text.
        
        Args:
            content: Structured content dictionary
        
        Returns:
            Formatted text
        """
        parts = []
        
        # Add title
        if content['title']:
            parts.append(f"# {content['title']}\n")
        
        # Add headings and content
        for heading in content['headings']:
            level = heading['level']
            prefix = '#' * int(level[1])  # h1 -> #, h2 -> ##, h3 -> ###
            parts.append(f"\n{prefix} {heading['text']}\n")
        
        # Add paragraphs
        if content['paragraphs']:
            parts.append('\n'.join(content['paragraphs']))
        
        # Add lists
        for list_items in content['lists']:
            parts.append('\n')
            for item in list_items:
                parts.append(f"- {item}")
        
        return '\n'.join(parts)
    
    def chunk_text(
        self,
        text: str,
        chunk_size: int = 1000,
        overlap: int = 100
    ) -> List[str]:
        """
        Split text into overlapping chunks for better context preservation.
        
        Args:
            text: Text to chunk
            chunk_size: Maximum chunk size in characters
            overlap: Overlap between chunks
        
        Returns:
            List of text chunks
        """
        if len(text) <= chunk_size:
            return [text]
        
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + chunk_size
            
            # Try to break at a sentence or paragraph
            if end < len(text):
                # Look for paragraph break
                next_para = text.find('\n\n', end - 100, end + 100)
                if next_para != -1:
                    end = next_para
                else:
                    # Look for sentence break
                    next_period = text.find('. ', end - 50, end + 50)
                    if next_period != -1:
                        end = next_period + 1
            
            chunks.append(text[start:end].strip())
            start = end - overlap if end < len(text) else end
        
        return chunks


# Global instance
web_scraper = WebScraper()
