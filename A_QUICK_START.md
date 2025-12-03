# 🚀 CozmoAI - Quick Start Guide

## Prerequisites

- Python 3.10+ (tested on 3.13)
- Twilio account with phone number
- API keys for: Deepgram, OpenAI, ElevenLabs

## 5-Minute Setup

### 1. Clone & Install

```bash
cd /Users/amarnagargoje/Documents/Projects/cozmoAI

# Run setup script
./scripts/setup.sh

# Or manual setup:
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure API Keys

Edit `.env` file with your API keys:

```bash
# Required
TWILIO_ACCOUNT_SID=your_account_sid
TWILIO_AUTH_TOKEN=your_auth_token
TWILIO_PHONE_NUMBER=+15551234567

DEEPGRAM_API_KEY=your_deepgram_key
OPENAI_API_KEY=your_openai_key
ELEVENLABS_API_KEY=your_elevenlabs_key

# LiveKit (use defaults for local dev)
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret
LIVEKIT_WS_URL=ws://localhost:7880
```

### 3. Setup Knowledge Base

```bash
source venv/bin/activate

# Ingest e-commerce data
python scripts/ingest_knowledge.py --local-only --clear

# Add Amazon returns policy
python scripts/ingest_knowledge.py \\
  --text-file data/knowledge_base/amazon_returns_policy.txt \\
  --category policies
```

### 4. Start Services

**Terminal 1** - LiveKit Server:
```bash
# Install LiveKit
curl -sSL https://get.livekit.io | bash

# Start LiveKit
livekit-server --dev
```

**Terminal 2** - CozmoAI Application:
```bash
cd /Users/amarnagargoje/Documents/Projects/cozmoAI
source venv/bin/activate

# Start FastAPI server
python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Configure Twilio

1. Go to [Twilio Console](https://console.twilio.com/)
2. Select your phone number
3. Under "Voice & Fax", set:
   - **A call comes in**: Webhook
   - **URL**: `https://your-domain.com/api/v1/telephony/incoming`
   - **HTTP Method**: POST

For local testing, use [ngrok](https://ngrok.com/):
```bash
ngrok http 8000
# Use the https URL in Twilio webhook
```

### 6. Make a Test Call

Call your Twilio number and try:

- "What is your return policy?"
- "Tell me about the wireless headphones"
- "How much does shipping cost?"
- "Do you have a fitness watch?"

## Test the System

### Health Check
```bash
curl http://localhost:8000/
curl http://localhost:8000/health
```

### Metrics
```bash
curl http://localhost:8000/metrics
curl http://localhost:8000/metrics/prometheus
```

### Knowledge Base
```python
python -c "from src.knowledge import vector_store; print(f'Documents: {vector_store.get_count()}')"
```

### Load Test
```bash
python scripts/load_test.py --calls 10 --ramp-up 2
```

## Troubleshooting

### "LiveKit not running"
```bash
# Check if LiveKit is running
ps aux | grep livekit-server

# Start LiveKit
livekit-server --dev
```

### "API key errors"
```bash
# Verify .env file exists and has keys
cat .env | grep API_KEY

# Test individual services
curl https://api.deepgram.com/v1/projects \\
  -H "Authorization: Token YOUR_KEY"
```

### "Knowledge base empty"
```bash
# Re-ingest data
python scripts/ingest_knowledge.py --local-only --clear
```

### "Import errors"
```bash
# Reinstall dependencies
pip install -r requirements.txt
```
