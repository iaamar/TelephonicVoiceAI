"""
WebSocket handler for Twilio Media Streams.
Manages bidirectional audio streaming between Twilio and the AI agent.
"""

import json
import logging
import asyncio
from typing import Optional, Callable
from fastapi import WebSocket, WebSocketDisconnect

from .audio_processor import AudioProcessor
from ..config import settings


logger = logging.getLogger(__name__)


class TwilioMediaStreamHandler:
    """
    Handles WebSocket connection for Twilio Media Streams.
    Receives audio from caller and sends TTS audio back.
    """
    
    def __init__(
        self,
        websocket: WebSocket,
        call_sid: str,
        on_audio_callback: Optional[Callable] = None,
        on_disconnect_callback: Optional[Callable] = None,
        websocket_already_accepted: bool = False
    ):
        """
        Initialize media stream handler.
        
        Args:
            websocket: FastAPI WebSocket connection
            call_sid: Twilio call SID
            on_audio_callback: Callback for processed audio (async function)
            on_disconnect_callback: Callback when connection closes (async function)
            websocket_already_accepted: Whether WebSocket is already accepted
        """
        self.websocket = websocket
        self.call_sid = call_sid
        self.on_audio_callback = on_audio_callback
        self.on_disconnect_callback = on_disconnect_callback
        self.websocket_already_accepted = websocket_already_accepted
        
        self.audio_processor = AudioProcessor()
        self.stream_sid: Optional[str] = None
        self.is_connected = websocket_already_accepted  # If already accepted, mark as connected
        self.sequence_number = 0
        self.stream_ready_event = asyncio.Event()  # Signal when stream is ready
        self.audio_queue = asyncio.Queue()  # Queue audio before stream is ready
        
        logger.info(f"TwilioMediaStreamHandler initialized for call {call_sid}")
    
    async def start(self) -> None:
        """Start handling the WebSocket connection."""
        try:
            # Only accept if not already accepted
            if not self.websocket_already_accepted:
                await self.websocket.accept()
                self.is_connected = True
                logger.info(f"WebSocket accepted for call {self.call_sid}")
            else:
                logger.info(f"WebSocket already accepted for call {self.call_sid}")
            
            # Main message loop
            while self.is_connected:
                try:
                    # Receive message from Twilio
                    data = await self.websocket.receive_text()
                    message = json.loads(data)
                    
                    await self._handle_message(message)
                    
                except WebSocketDisconnect:
                    logger.info(f"WebSocket disconnected for call {self.call_sid}")
                    break
                    
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON from Twilio: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"WebSocket error for call {self.call_sid}: {e}", exc_info=True)
            
        finally:
            self.is_connected = False
            if self.on_disconnect_callback:
                await self.on_disconnect_callback(self.call_sid)
    
    async def _handle_message(self, message: dict) -> None:
        """
        Handle incoming WebSocket message from Twilio.
        
        Twilio sends three types of messages:
        1. "connected" - Connection established
        2. "start" - Stream metadata
        3. "media" - Audio data chunks
        4. "stop" - Stream ended
        """
        event = message.get("event")
        
        if event == "connected":
            await self._handle_connected(message)
            
        elif event == "start":
            await self._handle_start(message)
            
        elif event == "media":
            await self._handle_media(message)
            
        elif event == "stop":
            await self._handle_stop(message)
            
        else:
            logger.warning(f"Unknown event type: {event}")
    
    async def _handle_connected(self, message: dict) -> None:
        """Handle 'connected' event from Twilio."""
        protocol = message.get("protocol", "unknown")
        version = message.get("version", "unknown")
        logger.info(f"Twilio Media Stream connected: {protocol} v{version}")
    
    async def _handle_start(self, message: dict) -> None:
        """Handle 'start' event with stream metadata."""
        start_data = message.get("start", {})
        self.stream_sid = start_data.get("streamSid")
        
        media_format = start_data.get("mediaFormat", {})
        custom_params = start_data.get("customParameters", {})
        
        logger.info(
            f"Stream started: {self.stream_sid} | "
            f"Format: {media_format} | "
            f"Call: {self.call_sid}"
        )
        
        # Signal that stream is ready to accept audio
        self.stream_ready_event.set()
        logger.info(f"Stream ready for audio transmission")
        
        # Send any queued audio
        asyncio.create_task(self._flush_audio_queue())
    
    async def _handle_media(self, message: dict) -> None:
        """
        Handle 'media' event with audio payload.
        
        Media message structure:
        {
            "event": "media",
            "streamSid": "...",
            "media": {
                "track": "inbound",
                "chunk": "1",
                "timestamp": "5",
                "payload": "<base64-encoded-mulaw-audio>"
            }
        }
        """
        media_data = message.get("media", {})
        payload = media_data.get("payload")
        
        if not payload:
            return
        
        # Process audio (mu-law → PCM, resample)
        pcm_audio = self.audio_processor.process_twilio_audio(payload)
        
        if pcm_audio and self.on_audio_callback:
            # Send processed audio to callback (STT, etc.)
            # The agent already knows its call_sid, so we only pass the audio data
            await self.on_audio_callback(pcm_audio)
    
    async def _handle_stop(self, message: dict) -> None:
        """Handle 'stop' event when stream ends."""
        stop_data = message.get("stop", {})
        logger.info(f"Stream stopped: {self.stream_sid}")
        self.is_connected = False
    
    async def send_audio(self, audio_base64: str, wait_for_ready: bool = True) -> None:
        """
        Send audio back to Twilio (TTS output).
        Queues audio if stream isn't ready yet.
        
        Args:
            audio_base64: Base64-encoded mu-law audio
            wait_for_ready: Queue audio if stream not ready (vs dropping it)
        """
        # If stream isn't ready yet, queue the audio
        if not self.stream_sid:
            if wait_for_ready:
                logger.info(f"Stream not ready, queueing {len(audio_base64)} bytes of audio")
                await self.audio_queue.put(audio_base64)
                return
            else:
                logger.warning(f"Stream not ready and wait_for_ready=False, dropping audio")
                return
        
        if not self.is_connected:
            logger.warning(f"Cannot send audio: not connected")
            return
        
        try:
            message = {
                "event": "media",
                "streamSid": self.stream_sid,
                "media": {
                    "payload": audio_base64
                }
            }
            
            await self.websocket.send_text(json.dumps(message))
            self.sequence_number += 1
            logger.info(f"Sent audio to Twilio: {len(audio_base64)} bytes")
            
        except Exception as e:
            logger.error(f"Failed to send audio: {e}", exc_info=True)
    
    async def _flush_audio_queue(self) -> None:
        """Send any queued audio once stream is ready."""
        queued_count = self.audio_queue.qsize()
        if queued_count > 0:
            logger.info(f"Flushing {queued_count} queued audio chunks")
            
            while not self.audio_queue.empty():
                try:
                    audio_base64 = await self.audio_queue.get()
                    await self.send_audio(audio_base64, wait_for_ready=False)
                except Exception as e:
                    logger.error(f"Error flushing audio queue: {e}")
    
    async def send_mark(self, mark_name: str) -> None:
        """
        Send a mark message to Twilio.
        Marks are used for timing and synchronization.
        
        Args:
            mark_name: Name of the mark
        """
        if not self.is_connected or not self.stream_sid:
            return
        
        try:
            message = {
                "event": "mark",
                "streamSid": self.stream_sid,
                "mark": {
                    "name": mark_name
                }
            }
            
            await self.websocket.send_text(json.dumps(message))
            
        except Exception as e:
            logger.error(f"Failed to send mark: {e}", exc_info=True)
    
    async def clear_audio_buffer(self) -> None:
        """
        Send 'clear' message to Twilio to stop playing queued audio.
        Useful for implementing barge-in.
        """
        if not self.is_connected or not self.stream_sid:
            return
        
        try:
            message = {
                "event": "clear",
                "streamSid": self.stream_sid
            }
            
            await self.websocket.send_text(json.dumps(message))
            logger.info("Sent clear command to Twilio (barge-in)")
            
        except Exception as e:
            logger.error(f"Failed to clear audio buffer: {e}", exc_info=True)
    
    async def close(self) -> None:
        """Close the WebSocket connection gracefully."""
        try:
            if self.is_connected:
                await self.websocket.close()
                self.is_connected = False
                logger.info(f"Closed WebSocket for call {self.call_sid}")
        except Exception as e:
            logger.error(f"Error closing WebSocket: {e}")
    
    def get_stats(self) -> dict:
        """
        Get stream statistics.
        
        Returns:
            Dictionary with stream stats
        """
        audio_stats = self.audio_processor.get_stats()
        
        return {
            "call_sid": self.call_sid,
            "stream_sid": self.stream_sid,
            "is_connected": self.is_connected,
            "sequence_number": self.sequence_number,
            **audio_stats
        }


