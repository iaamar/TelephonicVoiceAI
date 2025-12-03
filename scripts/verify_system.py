#!/usr/bin/env python3
"""
System verification script.
Checks that all components are properly configured and working.
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


def check_imports():
    """Test that all modules can be imported."""
    print("\n📦 Checking imports...")
    
    try:
        from src.main import app
        print("   ✅ Main application")
        
        from src.telephony import CallManager, TwilioHandler, CallSessionManager
        print("   ✅ Telephony module")
        
        from src.media import LiveKitClient, AudioProcessor, TwilioMediaStreamHandler
        print("   ✅ Media module")
        
        from src.ai import STTClient, LLMClient, TTSClient, VoiceAgent
        print("   ✅ AI module")
        
        from src.knowledge import vector_store, knowledge_retriever
        print("   ✅ Knowledge module")
        
        from src.observability import metrics_recorder, latency_tracker
        print("   ✅ Observability module")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Import error: {e}")
        return False


def check_config():
    """Check configuration."""
    print("\n⚙️  Checking configuration...")
    
    from src.config import settings
    
    checks = {
        "Twilio Account SID": bool(settings.twilio_account_sid),
        "Twilio Auth Token": bool(settings.twilio_auth_token),
        "Twilio Phone Number": bool(settings.twilio_phone_number),
        "Deepgram API Key": bool(settings.deepgram_api_key),
        "OpenAI API Key": bool(settings.openai_api_key),
        "ElevenLabs API Key": bool(settings.elevenlabs_api_key),
        "LiveKit configured": bool(settings.livekit_api_key),
    }
    
    all_good = True
    for check, result in checks.items():
        status = "✅" if result else "⚠️ "
        print(f"   {status} {check}")
        if not result:
            all_good = False
    
    if not all_good:
        print("\n   ⚠️  Some API keys not configured (okay for dev)")
    
    return True


def check_knowledge_base():
    """Check knowledge base."""
    print("\n📚 Checking knowledge base...")
    
    from src.knowledge import vector_store, knowledge_retriever
    
    count = vector_store.get_count()
    print(f"   ✅ Vector store initialized")
    print(f"   📊 Documents: {count}")
    
    if count == 0:
        print("   ⚠️  Knowledge base is empty. Run:")
        print("      python scripts/ingest_knowledge.py --local-only --clear")
        return False
    
    # Test search
    results = knowledge_retriever.retrieve("return policy", n_results=1)
    if results:
        print(f"   ✅ Search working (found {len(results)} results)")
    else:
        print("   ⚠️  Search not finding results")
        return False
    
    return True


def check_endpoints():
    """Check API endpoints."""
    print("\n🌐 Checking API endpoints...")
    
    from fastapi.testclient import TestClient
    from src.main import app
    
    client = TestClient(app)
    
    endpoints = [
        ("/", "Health check"),
        ("/health", "Service health"),
        ("/metrics", "JSON metrics"),
        ("/metrics/prometheus", "Prometheus metrics"),
        ("/api/v1/calls", "Call list"),
    ]
    
    all_good = True
    for path, desc in endpoints:
        try:
            response = client.get(path)
            status = "✅" if response.status_code == 200 else f"⚠️  ({response.status_code})"
            print(f"   {status} {path} - {desc}")
            if response.status_code != 200:
                all_good = False
        except Exception as e:
            print(f"   ❌ {path} - Error: {e}")
            all_good = False
    
    return all_good


def run_verification():
    """Run all verification checks."""
    print("="*60)
    print("        CozmoAI System Verification")
    print("="*60)
    
    results = {
        "Imports": check_imports(),
        "Configuration": check_config(),
        "Knowledge Base": check_knowledge_base(),
        "API Endpoints": check_endpoints(),
    }
    
    print("\n" + "="*60)
    print("         Verification Summary")
    print("="*60)
    
    for check, passed in results.items():
        status = "✅ PASS" if passed else "⚠️  WARN"
        print(f"   {status}: {check}")
    
    all_passed = all(results.values())
    
    if all_passed:
        print("\n🎉 All checks passed! System is ready!")
        print("\n📋 Next steps:")
        print("   1. Start LiveKit: livekit-server --dev")
        print("   2. Start CozmoAI: python -m uvicorn src.main:app --reload")
        print("   3. Configure Twilio webhook")
        print("   4. Make a test call!")
    else:
        print("\n⚠️  Some checks failed. Review warnings above.")
        print("   System may still work but with limited functionality.")
    
    print("="*60)
    
    return all_passed


if __name__ == "__main__":
    success = run_verification()
    sys.exit(0 if success else 1)

