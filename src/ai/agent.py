"""
AI Agent orchestrator - coordinates STT, LLM, and TTS for voice conversations.
Manages conversation state, turn-taking, and barge-in handling.
"""

import logging
import asyncio
from typing import Optional, Dict, Callable
from enum import Enum
from dataclasses import dataclass
from datetime import datetime

from .stt_client import STTClient
from .llm_client import LLMClient
from .tts_client import TTSClient
from ..media.audio_processor import AudioProcessor
from ..knowledge import knowledge_retriever
from ..config import settings


logger = logging.getLogger(__name__)


class AgentState(str, Enum):
    """Agent conversation states."""
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    ENDED = "ended"


@dataclass
class LatencyMetrics:
    """Track latency for each pipeline stage."""
    stt_start: Optional[datetime] = None
    stt_end: Optional[datetime] = None
    llm_start: Optional[datetime] = None
    llm_end: Optional[datetime] = None
    tts_start: Optional[datetime] = None
    tts_end: Optional[datetime] = None
    
    @property
    def stt_ms(self) -> float:
        """STT latency in milliseconds."""
        if self.stt_start and self.stt_end:
            return (self.stt_end - self.stt_start).total_seconds() * 1000
        return 0.0
    
    @property
    def llm_ms(self) -> float:
        """LLM latency in milliseconds."""
        if self.llm_start and self.llm_end:
            return (self.llm_end - self.llm_start).total_seconds() * 1000
        return 0.0
    
    @property
    def tts_ms(self) -> float:
        """TTS latency in milliseconds."""
        if self.tts_start and self.tts_end:
            return (self.tts_end - self.tts_start).total_seconds() * 1000
        return 0.0
    
    @property
    def total_ms(self) -> float:
        """Total pipeline latency in milliseconds."""
        return self.stt_ms + self.llm_ms + self.tts_ms


class VoiceAgent:
    """
    Voice AI Agent orchestrator.
    Coordinates the entire conversation pipeline: audio → STT → LLM → TTS → audio.
    """
    
    def __init__(
        self,
        call_sid: str,
        on_audio_output: Optional[Callable] = None,
        on_state_change: Optional[Callable] = None,
        on_barge_in: Optional[Callable] = None,
        system_prompt: Optional[str] = None
    ):
        """
        Initialize Voice AI Agent.
        
        Args:
            call_sid: Unique call identifier
            on_audio_output: Callback for audio to send to caller (async function)
            on_state_change: Callback when agent state changes (async function)
            on_barge_in: Callback to clear Twilio audio queue on interruption (async function)
            system_prompt: Custom system prompt for LLM
        """
        self.call_sid = call_sid
        self.on_audio_output = on_audio_output
        self.on_state_change = on_state_change
        self.on_barge_in = on_barge_in
        
        # Initialize components
        self.stt_client = STTClient(
            on_transcript_callback=self._on_transcript,
            on_error_callback=self._on_stt_error
        )
        
        self.llm_client = LLMClient(system_prompt=system_prompt)
        
        self.tts_client = TTSClient(default_voice="rachel")
        
        self.audio_processor = AudioProcessor()
        
        # State management
        self.state = AgentState.IDLE
        self.deepgram_connection = None
        self.is_active = False
        
        # Conversation tracking
        self.current_transcript = ""
        self.is_speaking = False
        self.silence_timeout_task = None
        
        # Latency tracking
        self.current_metrics = LatencyMetrics()
        self.metrics_history = []
        
        # Barge-in detection
        self.enable_barge_in = True
        self.speech_detected_during_playback = False
        
        logger.info(f"VoiceAgent initialized for call {call_sid}")
    
    async def start(self) -> None:
        """Start the voice agent conversation."""
        if self.is_active:
            logger.warning(f"Agent {self.call_sid} already active")
            return
        
        self.is_active = True
        await self._set_state(AgentState.IDLE)
        
        # Start STT streaming
        self.deepgram_connection = await self.stt_client.start_streaming(self.call_sid)
        
        if not self.deepgram_connection:
            logger.error(f"Failed to start STT for {self.call_sid}")
            return
        
        # Send greeting
        await self._send_greeting()
        
        # Start listening
        await self._set_state(AgentState.LISTENING)
        
        logger.info(f"Agent {self.call_sid} started")
    
    async def stop(self) -> None:
        """Stop the voice agent gracefully."""
        logger.info(f"Stopping agent {self.call_sid}")
        
        self.is_active = False
        await self._set_state(AgentState.ENDED)
        
        # Stop STT
        if self.deepgram_connection:
            await self.stt_client.finish_streaming(self.deepgram_connection)
        
        # Clear conversation
        self.llm_client.clear_conversation_history(self.call_sid)
        
        # Log final metrics
        self._log_metrics_summary()
    
    async def process_audio(self, audio_data: bytes) -> None:
        """
        Process incoming audio from caller.
        
        Args:
            audio_data: PCM audio bytes (16kHz, 16-bit, mono)
        """
        if not self.is_active or not self.deepgram_connection:
            return
        
        # Check for barge-in (caller speaking while agent is speaking)
        if self.is_speaking and self.enable_barge_in:
            # Detect if there's significant audio (not silence)
            is_silence = self.audio_processor.detect_silence(audio_data)
            
            if not is_silence:
                logger.info(f"Barge-in detected for {self.call_sid}")
                await self._handle_barge_in()
        
        # Send audio to STT
        await self.stt_client.send_audio(self.deepgram_connection, audio_data)
    
    async def _on_transcript(
        self,
        transcript: str,
        is_final: bool,
        call_sid: str,
        confidence: float
    ) -> None:
        """
        Handle transcript from STT.
        
        Args:
            transcript: Transcribed text
            is_final: Whether this is a final result
            call_sid: Call identifier
            confidence: Confidence score (0-1)
        """
        if not self.is_active or call_sid != self.call_sid:
            return
        
        if not is_final:
            # Interim result - just store for potential early processing
            self.current_transcript = transcript
            logger.debug(f"[{call_sid}] Interim: {transcript}")
            return
        
        # Final transcript - process it
        if not transcript.strip():
            return
        
        logger.info(f"[{call_sid}] Final transcript: {transcript} (confidence: {confidence:.2f})")
        
        # Reset metrics for new turn
        self.current_metrics = LatencyMetrics()
        self.current_metrics.stt_end = datetime.utcnow()
        
        # Process through LLM
        await self._set_state(AgentState.PROCESSING)
        await self._process_llm_response(transcript)
    
    async def _process_llm_response(self, user_message: str) -> None:
        """
        Process user message through LLM and generate TTS with streaming.
        Uses RAG (Retrieval Augmented Generation) if query requires knowledge base.
        
        Args:
            user_message: User's transcribed message
        """
        try:
            # Check if we should use knowledge base and start KB search in parallel
            use_kb = knowledge_retriever.should_use_knowledge_base(user_message)
            
            # Start KB retrieval in background (don't wait)
            kb_task = None
            if use_kb:
                kb_task = asyncio.create_task(
                    asyncio.to_thread(
                        knowledge_retriever.retrieve_and_format,
                        query=user_message,
                        n_results=3
                    )
                )
            
            # Wait for KB with aggressive timeout (300ms max, then proceed)
            if kb_task:
                try:
                    context = await asyncio.wait_for(kb_task, timeout=0.3)
                    if context:
                        # Inject context into the conversation
                        self.llm_client.add_system_message(
                            self.call_sid,
                            f"{context}\n\nBe BRIEF and conversational. Keep response to 1-2 sentences max."
                        )
                        logger.info(f"[{self.call_sid}] Using KB context ({len(context)} chars)")
                except asyncio.TimeoutError:
                    logger.warning(f"[{self.call_sid}] KB timeout (300ms), proceeding without")
            
            # Use STREAMING for much lower latency
            await self._process_llm_streaming(user_message)
            
        except Exception as e:
            logger.error(f"Error processing LLM response: {e}", exc_info=True)
            await self._set_state(AgentState.LISTENING)
    
    async def _process_llm_streaming(self, user_message: str) -> None:
        """
        Process LLM response with streaming - start speaking as soon as we have content.
        
        Args:
            user_message: User's message
        """
        try:
            self.current_metrics.llm_start = datetime.utcnow()
            await self._set_state(AgentState.SPEAKING)
            self.is_speaking = True
            
            # Buffer for collecting text to speak
            text_buffer = ""
            sentence_endings = {'.', '!', '?', '\n'}
            full_response = ""
            word_count = 0
            
            # Stream LLM tokens with aggressive chunking
            async for chunk in self.llm_client.get_completion_streaming(
                user_message,
                self.call_sid,
                max_tokens=60,  # Shorter for speed (was 80)
                temperature=0.7
            ):
                full_response += chunk
                text_buffer += chunk
                word_count += len(chunk.split())
                
                # Send after 4 words OR sentence ending (whichever comes first)
                # Ultra-aggressive chunking for sub-500ms latency
                should_send = (
                    any(text_buffer.strip().endswith(ending) for ending in sentence_endings) or
                    word_count >= 4  # Start speaking after just 4 words! (was 6)
                )
                
                if should_send:
                    sentence = text_buffer.strip()
                    if len(sentence) > 5:
                        # Generate TTS for this chunk immediately
                        await self._generate_and_send_speech_chunk(sentence)
                        text_buffer = ""
                        word_count = 0
            
            # Send any remaining text
            if text_buffer.strip():
                await self._generate_and_send_speech_chunk(text_buffer.strip())
            
            self.current_metrics.llm_end = datetime.utcnow()
            logger.info(f"[{self.call_sid}] LLM response: {full_response}")
            
            # Record metrics
            self._record_metrics()
            
            # Back to listening
            self.is_speaking = False
            await self._set_state(AgentState.LISTENING)
            
        except Exception as e:
            logger.error(f"Error in LLM streaming: {e}", exc_info=True)
            self.is_speaking = False
            await self._set_state(AgentState.LISTENING)
    
    async def _generate_and_send_speech_chunk(self, text: str) -> None:
        """
        Generate speech for a text chunk and send immediately (optimized).
        Uses fast TTS with immediate sending for low latency.
        
        Args:
            text: Text chunk to speak
        """
        try:
            if not self.current_metrics.tts_start:
                self.current_metrics.tts_start = datetime.utcnow()
            
            # Use fast TTS generation with optimized settings
            # Small chunks complete in 150-250ms
            audio_pcm = await self.tts_client.generate_speech(text)
            
            if not audio_pcm:
                logger.warning(f"No TTS audio for: {text[:50]}")
                return
            
            # Send audio immediately
            if self.on_audio_output:
                mulaw_base64 = self.audio_processor.process_tts_audio(audio_pcm)
                await self.on_audio_output(mulaw_base64, self.call_sid)
                logger.debug(f"Sent chunk: {len(text)} chars")
            
        except Exception as e:
            logger.error(f"Error generating speech chunk: {e}", exc_info=True)
    
    async def _generate_and_send_speech(self, text: str) -> None:
        """
        Generate speech from text and send to caller (non-streaming fallback).
        
        Args:
            text: Text to speak
        """
        try:
            await self._set_state(AgentState.SPEAKING)
            self.is_speaking = True
            
            # Generate TTS
            self.current_metrics.tts_start = datetime.utcnow()
            
            audio_pcm = await self.tts_client.generate_speech(text)
            
            self.current_metrics.tts_end = datetime.utcnow()
            
            if not audio_pcm:
                logger.error(f"No TTS audio generated for {self.call_sid}")
                self.is_speaking = False
                await self._set_state(AgentState.LISTENING)
                return
            
            # Send audio to caller via callback
            if self.on_audio_output:
                # Process audio for Twilio format (PCM → mu-law → base64)
                mulaw_base64 = self.audio_processor.process_tts_audio(audio_pcm)
                await self.on_audio_output(mulaw_base64, self.call_sid)
            
            # Record metrics
            self._record_metrics()
            
            # Back to listening after speech
            self.is_speaking = False
            await self._set_state(AgentState.LISTENING)
            
        except Exception as e:
            logger.error(f"Error generating speech: {e}", exc_info=True)
            self.is_speaking = False
            await self._set_state(AgentState.LISTENING)
    
    async def _send_greeting(self) -> None:
        """Send initial greeting to caller."""
        try:
            greeting = await self.llm_client.generate_greeting(
                self.call_sid,
                caller_info=None  # TODO: Pass caller info from CallManager
            )
            
            logger.info(f"[{self.call_sid}] Greeting: {greeting}")
            
            # Generate and send greeting speech
            # The WebSocket handler will wait for stream to be ready
            await self._generate_and_send_speech(greeting)
            
        except Exception as e:
            logger.error(f"Error sending greeting: {e}", exc_info=True)
            # Fallback greeting
            await self._generate_and_send_speech(
                "Hello! I'm Cozmo, your AI assistant. How can I help you today?"
            )
    
    async def _handle_barge_in(self) -> None:
        """Handle caller interrupting the agent."""
        logger.info(f"🛑 Barge-in detected for {self.call_sid}")
        
        # Stop current TTS playback
        self.is_speaking = False
        
        # Send clear command to Twilio to stop playing queued audio
        if self.on_barge_in:
            await self.on_barge_in(self.call_sid)
        
        # Reset to listening state immediately
        await self._set_state(AgentState.LISTENING)
        
        logger.info(f"✅ Barge-in handled - agent now listening")
    
    async def _on_stt_error(self, error: str, call_sid: str) -> None:
        """Handle STT errors."""
        logger.error(f"STT error for {call_sid}: {error}")
        
        # Try to recover or restart STT connection
        if self.is_active:
            # Attempt reconnection
            self.deepgram_connection = await self.stt_client.start_streaming(call_sid)
    
    async def _set_state(self, new_state: AgentState) -> None:
        """
        Change agent state and trigger callback.
        
        Args:
            new_state: New agent state
        """
        old_state = self.state
        self.state = new_state
        
        logger.info(f"[{self.call_sid}] State: {old_state} → {new_state}")
        
        if self.on_state_change:
            await self.on_state_change(self.call_sid, old_state, new_state)
    
    def _record_metrics(self) -> None:
        """Record current turn metrics to history."""
        self.metrics_history.append(self.current_metrics)
        
        logger.info(
            f"[{self.call_sid}] Latency - "
            f"STT: {self.current_metrics.stt_ms:.0f}ms, "
            f"LLM: {self.current_metrics.llm_ms:.0f}ms, "
            f"TTS: {self.current_metrics.tts_ms:.0f}ms, "
            f"Total: {self.current_metrics.total_ms:.0f}ms"
        )
    
    def _log_metrics_summary(self) -> None:
        """Log summary of all metrics for the call."""
        if not self.metrics_history:
            return
        
        avg_stt = sum(m.stt_ms for m in self.metrics_history) / len(self.metrics_history)
        avg_llm = sum(m.llm_ms for m in self.metrics_history) / len(self.metrics_history)
        avg_tts = sum(m.tts_ms for m in self.metrics_history) / len(self.metrics_history)
        avg_total = sum(m.total_ms for m in self.metrics_history) / len(self.metrics_history)
        
        logger.info(
            f"[{self.call_sid}] Metrics Summary - "
            f"Turns: {len(self.metrics_history)}, "
            f"Avg STT: {avg_stt:.0f}ms, "
            f"Avg LLM: {avg_llm:.0f}ms, "
            f"Avg TTS: {avg_tts:.0f}ms, "
            f"Avg Total: {avg_total:.0f}ms"
        )
    
    def get_metrics(self) -> Dict:
        """
        Get current agent metrics.
        
        Returns:
            Dictionary with agent metrics
        """
        if not self.metrics_history:
            return {
                "call_sid": self.call_sid,
                "state": self.state,
                "turns": 0,
                "average_latency_ms": 0,
            }
        
        avg_total = sum(m.total_ms for m in self.metrics_history) / len(self.metrics_history)
        
        return {
            "call_sid": self.call_sid,
            "state": self.state,
            "turns": len(self.metrics_history),
            "average_latency_ms": avg_total,
            "latest_metrics": {
                "stt_ms": self.current_metrics.stt_ms,
                "llm_ms": self.current_metrics.llm_ms,
                "tts_ms": self.current_metrics.tts_ms,
                "total_ms": self.current_metrics.total_ms,
            }
        }

