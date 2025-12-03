#!/usr/bin/env python3
"""
Script to ingest knowledge base content from URLs.
Fetches, processes, and stores content in ChromaDB.
"""

import sys
import os
import asyncio

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.knowledge.vector_store import vector_store
from src.knowledge.content_fetcher import content_fetcher


# URLs to ingest (configurable - add/remove as needed)
URLS_TO_INGEST = [
    {
        "url": "https://www.amazon.com/gp/help/customer/display.html/?nodeId=GKM69DUUYKQWKWX7",
        "category": "policies",
        "description": "Amazon Returns & Refunds Policy"
    },
    # Add more URLs here as needed
    # {
    #     "url": "https://example.com/shipping-info",
    #     "category": "policies",
    #     "description": "Shipping Information"
    # },
]


async def ingest_url(url_config: dict) -> int:
    """
    Ingest content from a single URL.
    
    Args:
        url_config: Dictionary with url, category, and description
    
    Returns:
        Number of documents ingested
    """
    url = url_config['url']
    category = url_config.get('category', 'general')
    description = url_config.get('description', url)
    
    print(f"\n📄 Processing: {description}")
    print(f"   URL: {url}")
    print(f"   Category: {category}")
    
    try:
        # Fetch and process
        documents = await content_fetcher.fetch_and_process(
            url=url,
            category=category,
            extract_sections=True
        )
        
        if not documents:
            print(f"   ⚠️  No content extracted")
            return 0
        
        # Prepare for ingestion
        texts = [doc['text'] for doc in documents]
        metadatas = [doc['metadata'] for doc in documents]
        
        # Add to vector store
        doc_ids = vector_store.add_documents(
            documents=texts,
            metadatas=metadatas
        )
        
        print(f"   ✅ Ingested {len(doc_ids)} document(s)")
        
        # Show sample
        if documents:
            sample = documents[0]
            print(f"   📝 Sample: {sample['metadata'].get('title', 'N/A')}")
            print(f"      {sample['text'][:150]}...")
        
        return len(doc_ids)
        
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return 0


async def main():
    """Main ingestion workflow."""
    print("🚀 Starting URL-based knowledge base ingestion...")
    print(f"📊 Current document count: {vector_store.get_count()}")
    print(f"🔗 URLs to process: {len(URLS_TO_INGEST)}")
    
    total_ingested = 0
    
    for url_config in URLS_TO_INGEST:
        count = await ingest_url(url_config)
        total_ingested += count
    
    print(f"\n{'='*60}")
    print(f"✨ Ingestion complete!")
    print(f"📊 Total documents ingested: {total_ingested}")
    print(f"📊 New total count: {vector_store.get_count()}")
    
    # Test search
    if total_ingested > 0:
        print(f"\n{'='*60}")
        print("🔍 Testing search...")
        
        test_queries = [
            "What is your return policy?",
            "How do I return an item?",
            "What items can be returned?"
        ]
        
        for query in test_queries:
            print(f"\n❓ Query: '{query}'")
            results = vector_store.search(query, n_results=2)
            
            if results['documents']:
                print(f"   Found {len(results['documents'])} result(s):")
                for i, (doc, dist, meta) in enumerate(zip(
                    results['documents'],
                    results['distances'],
                    results['metadatas']
                )):
                    print(f"\n   {i+1}. Distance: {dist:.4f}")
                    print(f"      Source: {meta.get('source', 'N/A')}")
                    print(f"      Title: {meta.get('title', 'N/A')}")
                    print(f"      Preview: {doc[:150]}...")
            else:
                print("   No results found")
    
    print(f"\n{'='*60}")
    print("🎉 Knowledge base ready for use!")


if __name__ == "__main__":
    asyncio.run(main())

