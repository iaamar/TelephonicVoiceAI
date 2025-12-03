#!/bin/bash
# Kill all services for CozmoAI

set -e

echo "🛑 Stopping CozmoAI services..."

# Kill uvicorn/FastAPI server on port 8000
PORT_8000_PID=$(lsof -ti:8000 2>/dev/null || true)
if [ -n "$PORT_8000_PID" ]; then
    echo "Killing process on port 8000 (PID: $PORT_8000_PID)"
    kill -9 $PORT_8000_PID 2>/dev/null || true
    echo "✅ Stopped FastAPI server"
else
    echo "ℹ️  No process found on port 8000"
fi

# Kill uvicorn processes
UVICORN_PIDS=$(pgrep -f "uvicorn.*src.main:app" || true)
if [ -n "$UVICORN_PIDS" ]; then
    echo "Killing uvicorn processes: $UVICORN_PIDS"
    echo "$UVICORN_PIDS" | xargs kill -9 2>/dev/null || true
    echo "✅ Stopped uvicorn processes"
else
    echo "ℹ️  No uvicorn processes found"
fi

# Kill LiveKit server
LIVEKIT_PID=$(pgrep -f "livekit-server" || true)
if [ -n "$LIVEKIT_PID" ]; then
    echo "Killing LiveKit server (PID: $LIVEKIT_PID)"
    kill -9 $LIVEKIT_PID 2>/dev/null || true
    echo "✅ Stopped LiveKit server"
else
    echo "ℹ️  No LiveKit server process found"
fi

# Kill any Python processes related to this project
PROJECT_PYTHON_PIDS=$(ps aux | grep -E "python.*cozmoAI|python.*src/main" | grep -v grep | awk '{print $2}' || true)
if [ -n "$PROJECT_PYTHON_PIDS" ]; then
    echo "Killing Python processes related to project: $PROJECT_PYTHON_PIDS"
    echo "$PROJECT_PYTHON_PIDS" | xargs kill -9 2>/dev/null || true
    echo "✅ Stopped project Python processes"
else
    echo "ℹ️  No project-related Python processes found"
fi

echo ""
echo "✅ All services stopped (or no services were running)"





