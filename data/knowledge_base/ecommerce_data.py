"""
E-commerce knowledge base data.
Sample products, policies, and FAQs for the AI agent.
"""

# Product catalog
PRODUCTS = [
    {
        "name": "Wireless Bluetooth Headphones Pro",
        "price": "$199.99",
        "description": "Premium over-ear wireless headphones with active noise cancellation, 30-hour battery life, and studio-quality sound. Available in black, silver, and blue.",
        "features": "Active noise cancellation, 30-hour battery, Bluetooth 5.0, touch controls, carrying case included",
        "in_stock": True,
        "category": "products"
    },
    {
        "name": "Smart Fitness Watch",
        "price": "$299.99",
        "description": "Advanced fitness tracking watch with heart rate monitor, GPS, sleep tracking, and 50+ workout modes. Water-resistant up to 50 meters.",
        "features": "Heart rate monitor, GPS tracking, sleep analysis, 7-day battery life, smartphone notifications",
        "in_stock": True,
        "category": "products"
    },
    {
        "name": "4K Ultra HD Smart TV 55-inch",
        "price": "$699.99",
        "description": "Stunning 55-inch 4K TV with HDR support, built-in streaming apps, and voice control. Perfect for movies and gaming.",
        "features": "4K UHD resolution, HDR10+, 120Hz refresh rate, built-in Alexa, 4 HDMI ports",
        "in_stock": True,
        "category": "products"
    },
    {
        "name": "Portable Laptop Stand",
        "price": "$49.99",
        "description": "Ergonomic adjustable laptop stand made from premium aluminum. Foldable and portable design, compatible with all laptop sizes.",
        "features": "6 height adjustments, aluminum construction, non-slip silicone pads, ventilated design",
        "in_stock": True,
        "category": "products"
    },
    {
        "name": "Mechanical Gaming Keyboard RGB",
        "price": "$149.99",
        "description": "Professional gaming keyboard with mechanical switches, customizable RGB lighting, and programmable macro keys.",
        "features": "Cherry MX switches, per-key RGB, dedicated media controls, USB passthrough, braided cable",
        "in_stock": False,  # Out of stock example
        "category": "products"
    },
    {
        "name": "Wireless Mouse Ergonomic",
        "price": "$59.99",
        "description": "Comfortable ergonomic wireless mouse with precision tracking and long battery life. Reduces wrist strain during extended use.",
        "features": "2.4GHz wireless, 1600 DPI, ergonomic design, 18-month battery life, 5 programmable buttons",
        "in_stock": True,
        "category": "products"
    },
]

# Company policies
POLICIES = [
    {
        "title": "Shipping Policy",
        "content": "We offer free standard shipping on all orders over $50 within the continental United States. Standard shipping takes 5-7 business days. Express shipping is available for $15 and takes 2-3 business days. International shipping is available to select countries and costs vary by location. All orders are processed within 24 hours on business days.",
        "category": "policies"
    },
    {
        "title": "Return Policy",
        "content": "We accept returns within 30 days of purchase for a full refund. Items must be in original condition with all tags and packaging. To initiate a return, please contact our customer service team with your order number. Refunds are processed within 5-7 business days after we receive the returned item. Shipping costs for returns are the customer's responsibility unless the item is defective.",
        "category": "policies"
    },
    {
        "title": "Warranty Information",
        "content": "All electronic products come with a 1-year manufacturer's warranty covering defects in materials and workmanship. Extended warranty options are available at checkout. The warranty does not cover damage from accidents, misuse, or normal wear and tear. To claim warranty service, please contact us with your order number and description of the issue.",
        "category": "policies"
    },
    {
        "title": "Payment Methods",
        "content": "We accept all major credit cards (Visa, Mastercard, American Express, Discover), PayPal, Apple Pay, and Google Pay. All payments are processed securely using industry-standard encryption. We do not store your credit card information on our servers.",
        "category": "policies"
    },
    {
        "title": "Price Match Guarantee",
        "content": "We guarantee the best prices. If you find a lower price on an identical item from an authorized retailer within 14 days of your purchase, we'll match that price and refund you the difference. Contact our customer service with proof of the lower price to claim your price match.",
        "category": "policies"
    },
]

# Frequently asked questions
FAQS = [
    {
        "question": "How do I track my order?",
        "answer": "Once your order ships, you'll receive an email with a tracking number. You can also log into your account on our website and view your order history to see tracking information for all your orders.",
        "category": "faqs"
    },
    {
        "question": "Can I change or cancel my order?",
        "answer": "Orders can be modified or cancelled within 2 hours of placement. After that, the order enters processing and cannot be changed. Contact customer service immediately if you need to make changes.",
        "category": "faqs"
    },
    {
        "question": "Do you offer gift wrapping?",
        "answer": "Yes! Gift wrapping is available for $5 per item. You can select this option at checkout and add a personalized message. Gift receipts (without prices) are included automatically.",
        "category": "faqs"
    },
    {
        "question": "What if my item arrives damaged?",
        "answer": "We're sorry if your item arrived damaged. Please contact us within 48 hours of delivery with photos of the damage. We'll arrange for a replacement or full refund, including return shipping costs.",
        "category": "faqs"
    },
    {
        "question": "Do you have a loyalty program?",
        "answer": "Yes! Our rewards program gives you 1 point for every dollar spent. Points can be redeemed for discounts on future purchases. Sign up is free and you'll get 100 bonus points just for joining.",
        "category": "faqs"
    },
]

# Store information
STORE_INFO = [
    {
        "title": "Customer Service Hours",
        "content": "Our customer service team is available Monday through Friday, 9 AM to 6 PM EST. We also offer live chat support during business hours. For urgent matters outside business hours, please email support@ourstore.com and we'll respond within 24 hours.",
        "category": "info"
    },
    {
        "title": "About Us",
        "content": "We're a family-owned e-commerce business specializing in electronics and tech accessories. Founded in 2020, we're committed to providing high-quality products at competitive prices with excellent customer service. We're based in Austin, Texas and ship nationwide.",
        "category": "info"
    },
]

def get_all_documents():
    """
    Get all knowledge base documents formatted for ingestion.
    
    Returns:
        List of (document_text, metadata) tuples
    """
    documents = []
    
    # Add products
    for product in PRODUCTS:
        doc_text = (
            f"Product: {product['name']}\n"
            f"Price: {product['price']}\n"
            f"Description: {product['description']}\n"
            f"Features: {product['features']}\n"
            f"In Stock: {'Yes' if product['in_stock'] else 'No - currently out of stock'}"
        )
        metadata = {
            "category": product['category'],
            "type": "product",
            "name": product['name'],
            "in_stock": product['in_stock']
        }
        documents.append((doc_text, metadata))
    
    # Add policies
    for policy in POLICIES:
        doc_text = f"{policy['title']}\n\n{policy['content']}"
        metadata = {
            "category": policy['category'],
            "type": "policy",
            "title": policy['title']
        }
        documents.append((doc_text, metadata))
    
    # Add FAQs
    for faq in FAQS:
        doc_text = f"Q: {faq['question']}\nA: {faq['answer']}"
        metadata = {
            "category": faq['category'],
            "type": "faq",
            "question": faq['question']
        }
        documents.append((doc_text, metadata))
    
    # Add store info
    for info in STORE_INFO:
        doc_text = f"{info['title']}\n\n{info['content']}"
        metadata = {
            "category": info['category'],
            "type": "info",
            "title": info['title']
        }
        documents.append((doc_text, metadata))
    
    return documents


