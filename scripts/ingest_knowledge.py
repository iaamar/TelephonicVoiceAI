#!/usr/bin/env python3
"""
Script to ingest knowledge base into ChromaDB.
Supports:
1. Local documents (data/knowledge_base/ecommerce_data.py)
2. URLs (scrapes web content)
3. Plain text files
"""

import sys
import os
import argparse

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.knowledge.vector_store import vector_store
from src.knowledge.web_scraper import web_scraper
from src.knowledge.text_loader import text_loader
from data.knowledge_base.ecommerce_data import get_all_documents


def ingest_local_data():
    """Ingest local e-commerce data."""
    print("\n📦 Ingesting local e-commerce data...")
    documents = get_all_documents()
    
    texts = [doc[0] for doc in documents]
    metadatas = [doc[1] for doc in documents]
    
    doc_ids = vector_store.add_documents(texts, metadatas)
    print(f"✅ Ingested {len(doc_ids)} local documents")
    
    return len(doc_ids)


def ingest_url(url: str, category: str = "external", chunk: bool = True):
    """
    Ingest content from a URL.
    
    Args:
        url: URL to scrape
        category: Category for the content
        chunk: Whether to split into chunks
    """
    print(f"\n🌐 Scraping URL: {url}")
    
    content = web_scraper.scrape_url(url, structured=True)
    
    if not content:
        print(f"❌ Failed to scrape {url}")
        return 0
    
    print(f"✅ Scraped {content['length']} characters from {content['domain']}")
    
    # Split into chunks if needed
    if chunk and content['length'] > 1000:
        chunks = web_scraper.chunk_text(content['text'], chunk_size=1000, overlap=100)
        print(f"📄 Split into {len(chunks)} chunks")
    else:
        chunks = [content['text']]
    
    # Create metadata for each chunk
    metadatas = []
    for i, chunk_text in enumerate(chunks):
        metadata = {
            'category': category,
            'type': 'web_content',
            'url': url,
            'domain': content['domain'],
            'chunk_index': i,
            'total_chunks': len(chunks)
        }
        metadatas.append(metadata)
    
    # Ingest into vector store
    doc_ids = vector_store.add_documents(chunks, metadatas)
    print(f"✅ Ingested {len(doc_ids)} chunks from {url}")
    
    return len(doc_ids)


def ingest_urls_from_file(file_path: str, category: str = "external"):
    """
    Ingest multiple URLs from a text file (one URL per line).
    
    Args:
        file_path: Path to file with URLs
        category: Category for all URLs
    """
    print(f"\n📂 Reading URLs from: {file_path}")
    
    try:
        with open(file_path, 'r') as f:
            urls = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        
        print(f"Found {len(urls)} URLs to process")
        
        total_ingested = 0
        for i, url in enumerate(urls, 1):
            print(f"\n[{i}/{len(urls)}] Processing: {url}")
            count = ingest_url(url, category)
            total_ingested += count
        
        print(f"\n✅ Total: Ingested {total_ingested} chunks from {len(urls)} URLs")
        return total_ingested
        
    except FileNotFoundError:
        print(f"❌ File not found: {file_path}")
        return 0
    except Exception as e:
        print(f"❌ Error reading file: {e}")
        return 0


def show_stats():
    """Show knowledge base statistics."""
    print("\n📊 Knowledge Base Statistics:")
    print(f"   Total documents: {vector_store.get_count()}")
    
    # Test search
    print("\n🔍 Testing search functionality...")
    test_queries = [
        "What is your return policy?",
        "Tell me about shipping",
        "What products do you have?"
    ]
    
    for query in test_queries:
        results = vector_store.search(query, n_results=1)
        if results['documents']:
            print(f"\n   Q: {query}")
            print(f"   A: {results['documents'][0][:100]}...")


def ingest_text_file(file_path: str, category: str = "text"):
    """
    Ingest content from a text file.
    
    Args:
        file_path: Path to text file
        category: Category for the content
    """
    print(f"\n📄 Loading text file: {file_path}")
    
    documents = text_loader.load_and_prepare(file_path, category, chunk=True)
    
    if not documents:
        print(f"❌ Failed to load {file_path}")
        return 0
    
    texts = [doc[0] for doc in documents]
    metadatas = [doc[1] for doc in documents]
    
    doc_ids = vector_store.add_documents(texts, metadatas)
    print(f"✅ Ingested {len(doc_ids)} chunks from {file_path}")
    
    return len(doc_ids)


def main():
    """Main ingestion function."""
    parser = argparse.ArgumentParser(description='Ingest data into knowledge base')
    parser.add_argument('--url', type=str, help='Single URL to ingest')
    parser.add_argument('--urls-file', type=str, help='File containing URLs (one per line)')
    parser.add_argument('--text-file', type=str, help='Text file to ingest')
    parser.add_argument('--category', type=str, default='external', help='Category for ingested content')
    parser.add_argument('--local-only', action='store_true', help='Only ingest local e-commerce data')
    parser.add_argument('--clear', action='store_true', help='Clear existing data before ingesting')
    parser.add_argument('--no-chunk', action='store_true', help='Do not chunk large content')
    
    args = parser.parse_args()
    
    print("🚀 Starting knowledge base ingestion...")
    print(f"📊 Current document count: {vector_store.get_count()}")
    
    # Clear if requested
    if args.clear:
        print("\n🗑️  Clearing existing knowledge base...")
        vector_store.clear_collection()
        print(f"✅ Cleared. New count: {vector_store.get_count()}")
    
    total_ingested = 0
    
    try:
        # Ingest local data if not URL-only mode
        if args.local_only or (not args.url and not args.urls_file and not args.text_file):
            count = ingest_local_data()
            total_ingested += count
        
        # Ingest single URL
        if args.url:
            count = ingest_url(args.url, args.category, chunk=not args.no_chunk)
            total_ingested += count
        
        # Ingest URLs from file
        if args.urls_file:
            count = ingest_urls_from_file(args.urls_file, args.category)
            total_ingested += count
        
        # Ingest text file
        if args.text_file:
            count = ingest_text_file(args.text_file, args.category)
            total_ingested += count
        
        # Show final stats
        print(f"\n{'='*60}")
        print(f"✨ Ingestion complete!")
        print(f"   Documents ingested: {total_ingested}")
        print(f"   Total in knowledge base: {vector_store.get_count()}")
        print(f"{'='*60}")
        
        # Show stats
        show_stats()
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Ingestion interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error during ingestion: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()


