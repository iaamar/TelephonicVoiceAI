#!/bin/bash
# Start all required services for CozmoAI

set -e

echo "🚀 Starting CozmoAI Voice Agent System..."

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found. Run scripts/setup.sh first."
    exit 1
fi

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found. Run scripts/setup.sh first."
    exit 1
fi

# Activate virtual environment
source venv/bin/activate

# Check if LiveKit server is running
if ! pgrep -x "livekit-server" > /dev/null; then
    echo "⚠️  LiveKit server is not running."
    echo "Please start LiveKit server in a separate terminal:"
    echo "  livekit-server --dev"
    echo ""
    read -p "Press Enter when LiveKit is running, or Ctrl+C to exit..."
fi

echo "✅ LiveKit server is running"

# Start FastAPI application
echo "🌐 Starting FastAPI server..."
python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload


