"""
FastAPI application entry point.
Handles webhook endpoints for Twilio and provides API for call management.
"""

import logging
import json
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, HTTPException, Header, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from typing import Optional

from .config import settings
from .telephony import CallManager, TwilioHandler, CallSessionManager, CallState
from .media import livekit_client
from .observability import metrics_recorder, latency_tracker
from .ai import health_checker
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Global instances
call_manager = CallManager()
twilio_handler = TwilioHandler()
session_manager = CallSessionManager(call_manager, livekit_client)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown."""
    logger.info("🚀 Starting CozmoAI Voice Agent System")
    logger.info(f"Environment: {settings.env}")
    logger.info(f"Max concurrent calls: {settings.max_concurrent_calls}")
    
    # Startup: Initialize services
    # TODO: Initialize LiveKit client, AI services, etc.
    
    yield
    
    # Shutdown: Cleanup
    logger.info("🛑 Shutting down CozmoAI Voice Agent System")
    # TODO: Close connections, cleanup resources


app = FastAPI(
    title="CozmoAI Voice Agent",
    description="Production-ready voice AI agent system for PSTN calls",
    version="0.1.0",
    lifespan=lifespan
)


@app.get("/")
async def root():
    """Health check endpoint."""
    active_calls = await call_manager.get_active_calls_count()
    return {
        "status": "healthy",
        "service": "CozmoAI Voice Agent",
        "version": "0.1.0",
        "active_calls": active_calls,
        "max_concurrent_calls": settings.max_concurrent_calls
    }


@app.get("/health")
async def health_check():
    """
    Comprehensive health check for all services.
    Checks external dependencies (Deepgram, OpenAI, ElevenLabs, LiveKit).
    """
    health_status = await health_checker.check_all()
    
    # Determine HTTP status code
    status_code = 200 if health_status["overall_status"] == "healthy" else 503
    
    return Response(
        content=json.dumps(health_status, indent=2),
        media_type="application/json",
        status_code=status_code
    )


@app.post("/api/v1/telephony/incoming", response_class=PlainTextResponse)
async def handle_incoming_call(
    request: Request,
    x_twilio_signature: Optional[str] = Header(None)
):
    """
    Twilio webhook endpoint for incoming calls.
    
    Twilio hits this endpoint when a call comes in to your number.
    We validate the request, create a call session, and return TwiML
    to connect the call to our media stream.
    """
    try:
        # Parse form data
        form_data = await request.form()
        form_dict = dict(form_data)
        
        # Validate request came from Twilio (in production)
        if settings.env == "production" and x_twilio_signature:
            url = str(request.url)
            if not twilio_handler.validate_request(url, form_dict, x_twilio_signature):
                logger.warning("Invalid Twilio signature")
                raise HTTPException(status_code=403, detail="Invalid signature")
        
        # Extract call information
        call_info = twilio_handler.extract_call_info(form_dict)
        call_sid = call_info["call_sid"]
        
        logger.info(f"📞 Incoming call: {call_sid} from {call_info['from']}")
        
        # Check concurrent call limit
        active_calls = await call_manager.get_active_calls_count()
        if active_calls >= settings.max_concurrent_calls:
            logger.warning(f"Max concurrent calls reached: {active_calls}")
            return twilio_handler.generate_simple_twiml(
                "We're sorry, all agents are currently busy. Please try again later."
            )
        
        # Create call session
        await call_manager.create_call(
            call_sid=call_sid,
            from_number=call_info["from"],
            to_number=call_info["to"],
            metadata=call_info
        )
        
        await call_manager.update_call_state(call_sid, CallState.CONNECTED)
        
        # Record metrics
        metrics_recorder.record_call_started()
        
        # Generate WebSocket URL for Twilio Media Streams
        # Construct the full WebSocket URL (ngrok URL or your domain)
        base_url = str(request.base_url)
        ws_protocol = "wss" if base_url.startswith("https") else "ws"
        ws_host = base_url.replace("http://", "").replace("https://", "").rstrip("/")
        websocket_url = f"{ws_protocol}://{ws_host}/ws/call/{call_sid}"
        
        logger.info(f"Connecting call {call_sid} to WebSocket: {websocket_url}")
        
        # Generate TwiML to connect the call to our WebSocket
        return twilio_handler.generate_connect_twiml(
            call_sid=call_sid,
            websocket_url=websocket_url
        )
        
    except Exception as e:
        logger.error(f"Error handling incoming call: {e}", exc_info=True)
        return twilio_handler.generate_simple_twiml(
            "We're sorry, an error occurred. Please try again later."
        )


@app.post("/api/v1/telephony/status")
async def handle_call_status(request: Request):
    """
    Twilio webhook endpoint for call status updates.
    
    Receives updates about call lifecycle: ringing, answered, completed, etc.
    """
    try:
        form_data = await request.form()
        call_info = twilio_handler.extract_call_info(dict(form_data))
        
        call_sid = call_info["call_sid"]
        status = call_info["call_status"]
        
        logger.info(f"Call {call_sid} status: {status}")
        
        # Update call state based on Twilio status
        if status == "completed":
            await call_manager.end_call(call_sid)
        elif status == "failed" or status == "busy" or status == "no-answer":
            await call_manager.update_call_state(call_sid, CallState.FAILED)
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Error handling call status: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}


@app.get("/api/v1/calls")
async def get_calls():
    """Get all call sessions (for monitoring)."""
    calls = await call_manager.get_all_calls()
    return {
        "total": len(calls),
        "active": await call_manager.get_active_calls_count(),
        "calls": [
            {
                "call_sid": call.call_sid,
                "from": call.from_number,
                "to": call.to_number,
                "state": call.state,
                "duration": call.duration_seconds,
                "livekit_room": call.livekit_room_name
            }
            for call in calls.values()
        ]
    }


@app.get("/api/v1/calls/{call_sid}")
async def get_call(call_sid: str):
    """Get details of a specific call."""
    call = await call_manager.get_call(call_sid)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    
    return {
        "call_sid": call.call_sid,
        "from": call.from_number,
        "to": call.to_number,
        "state": call.state,
        "duration": call.duration_seconds,
        "livekit_room": call.livekit_room_name,
        "start_time": call.start_time.isoformat(),
        "end_time": call.end_time.isoformat() if call.end_time else None,
        "metadata": call.metadata
    }


@app.get("/metrics")
async def metrics_json():
    """
    JSON metrics endpoint (human-readable).
    """
    active_calls = await call_manager.get_active_calls_count()
    all_calls = await call_manager.get_all_calls()
    active_sessions = session_manager.get_active_session_count()
    
    # Get latency stats
    latency_stats = latency_tracker.get_global_stats()
    
    return {
        "calls": {
            "active": active_calls,
            "total": len(all_calls),
            "max_concurrent": settings.max_concurrent_calls,
            "utilization": active_calls / settings.max_concurrent_calls if settings.max_concurrent_calls > 0 else 0
        },
        "sessions": {
            "active": active_sessions
        },
        "latency": latency_stats,
        "knowledge_base": {
            "documents": 22  # TODO: Get from vector_store
        }
    }


@app.get("/metrics/prometheus")
async def metrics_prometheus():
    """
    Prometheus-compatible metrics endpoint.
    Use this for Prometheus scraping.
    """
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.websocket("/ws/call/{call_sid}")
async def websocket_media_stream(websocket: WebSocket, call_sid: str):
    """
    WebSocket endpoint for Twilio Media Streams.
    This is where the real-time audio streaming happens.
    
    Flow:
    1. Twilio connects via WebSocket
    2. Audio streams in (caller speech)
    3. Process through STT → LLM → TTS
    4. Audio streams out (agent speech)
    5. Connection closes when call ends
    """
    logger.info(f"WebSocket connection request for call {call_sid}")
    
    # Accept the WebSocket connection immediately
    await websocket.accept()
    logger.info(f"WebSocket accepted for call {call_sid}")
    
    try:
        # Get call info
        call = await call_manager.get_call(call_sid)
        if not call:
            logger.error(f"Call {call_sid} not found")
            await websocket.close(code=1008, reason="Call not found")
            return
        
        # Start call session (agent, media handler, LiveKit room)
        # This will initialize everything but not accept the websocket (already done)
        success = await session_manager.start_call_session(
            call_sid=call_sid,
            websocket=websocket,
            caller_info={
                "from": call.from_number,
                "to": call.to_number
            },
            websocket_already_accepted=True
        )
        
        if not success:
            logger.error(f"Failed to start session for {call_sid}")
            await websocket.close(code=1011, reason="Session start failed")
            return
        
        logger.info(f"Call session {call_sid} running")
        
        # Keep the connection open by waiting for messages
        # The media handler will process messages in the background
        while True:
            try:
                # Just keep the connection alive
                # The actual message handling is done by the media handler
                await asyncio.sleep(1)
                
                # Check if session is still active
                session = session_manager.get_session_info(call_sid)
                if not session:
                    logger.info(f"Session {call_sid} ended, closing WebSocket")
                    break
                    
            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected for call {call_sid}")
                break
        
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for call {call_sid}")
        
    except Exception as e:
        logger.error(f"WebSocket error for call {call_sid}: {e}", exc_info=True)
        
    finally:
        await session_manager.end_call_session(call_sid)


@app.get("/api/v1/sessions")
async def get_active_sessions():
    """Get all active call sessions with agent metrics."""
    sessions = session_manager.get_all_sessions_info()
    return {
        "count": len(sessions),
        "sessions": sessions
    }


@app.get("/api/v1/sessions/{call_sid}")
async def get_session(call_sid: str):
    """Get details of a specific call session."""
    session = session_manager.get_session_info(call_sid)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host=settings.host,
        port=settings.port,
        reload=(settings.env == "development")
    )

