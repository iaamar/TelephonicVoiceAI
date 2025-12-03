"""
Speech-to-Text client using Deepgram.
Provides streaming STT with low latency for real-time conversations.
"""

import logging
import asyncio
from typing import Optional, Callable, Dict
from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
)

from ..config import settings


logger = logging.getLogger(__name__)


class STTClient:
    """
    Streaming Speech-to-Text client using Deepgram.
    Converts caller audio to text in real-time.
    """
    
    def __init__(
        self,
        on_transcript_callback: Optional[Callable] = None,
        on_error_callback: Optional[Callable] = None
    ):
        """
        Initialize Deepgram STT client.
        
        Args:
            on_transcript_callback: Async callback for transcripts (transcript, is_final, call_sid)
            on_error_callback: Async callback for errors (error, call_sid)
        """
        self.api_key = settings.deepgram_api_key
        self.on_transcript = on_transcript_callback
        self.on_error = on_error_callback
        
        if not self.api_key:
            logger.warning("Deepgram API key not configured")
            self.deepgram = None
        else:
            config = DeepgramClientOptions(options={"keepalive": "true"})
            self.deepgram = DeepgramClient(self.api_key, config)
            logger.info("Deepgram STT client initialized")
    
    async def start_streaming(
        self,
        call_sid: str,
        language: str = "en-US",
        model: str = "nova-2",  # Latest Deepgram model
        interim_results: bool = True,
        punctuate: bool = True,
        smart_format: bool = True
    ) -> Optional[object]:
        """
        Start a streaming STT session.
        
        Args:
            call_sid: Call identifier
            language: Language code (e.g., 'en-US')
            model: Deepgram model to use
            interim_results: Return partial results
            punctuate: Add punctuation
            smart_format: Intelligent formatting
        
        Returns:
            Deepgram live transcription connection object
        """
        if not self.deepgram:
            logger.error("Deepgram not initialized (missing API key)")
            return None
        
        try:
            # Get live client
            dg_connection = self.deepgram.listen.asynclive.v("1")
            
            # Configure streaming options using LiveOptions
            options = LiveOptions(
                language=language,
                model=model,
                interim_results=interim_results,
                punctuate=punctuate,
                smart_format=smart_format,
                encoding="linear16",  # PCM 16-bit
                sample_rate=settings.stt_sample_rate,
                channels=1,
                endpointing=300,  # ms of silence to consider end of speech
            )
            
            # Register event handlers
            # In Deepgram v3, callbacks receive result as keyword argument
            # Deepgram expects a coroutine, not a Task, so we call the async function directly
            async def on_transcript_wrapper(self_arg, result, **kwargs):
                await self._on_transcript_received(result, call_sid)
            
            async def on_error_wrapper(self_arg, error, **kwargs):
                await self._on_error_received(error, call_sid)
            
            dg_connection.on(LiveTranscriptionEvents.Transcript, on_transcript_wrapper)
            dg_connection.on(LiveTranscriptionEvents.Error, on_error_wrapper)
            
            # Start the connection
            if await dg_connection.start(options):
                logger.info(f"Started Deepgram streaming for call {call_sid}")
                return dg_connection
            else:
                logger.error(f"Failed to start Deepgram connection for call {call_sid}")
                return None
            
        except Exception as e:
            logger.error(f"Failed to start Deepgram streaming: {e}", exc_info=True)
            if self.on_error:
                await self.on_error(str(e), call_sid)
            return None
    
    async def send_audio(
        self,
        connection: object,
        audio_data: bytes
    ) -> None:
        """
        Send audio chunk to Deepgram for transcription.
        
        Args:
            connection: Deepgram live connection
            audio_data: PCM audio bytes
        """
        if not connection:
            return
        
        try:
            # In Deepgram v3, send() is async and must be awaited
            await connection.send(audio_data)
            
        except Exception as e:
            logger.error(f"Failed to send audio to Deepgram: {e}")
    
    async def finish_streaming(self, connection: object) -> None:
        """
        Finish the streaming session gracefully.
        
        Args:
            connection: Deepgram live connection
        """
        if not connection:
            return
        
        try:
            await connection.finish()
            logger.info("Deepgram streaming session finished")
            
        except Exception as e:
            logger.error(f"Error finishing Deepgram session: {e}")
    
    async def _on_transcript_received(
        self,
        transcript_result,
        call_sid: str
    ) -> None:
        """
        Handle transcript received from Deepgram.
        
        Args:
            transcript_result: Deepgram transcript data (v3 format)
            call_sid: Call identifier
        """
        try:
            # Extract transcript from Deepgram v3 response
            # The result comes as a Result object with attributes
            if hasattr(transcript_result, 'is_final') and transcript_result.is_final:
                if hasattr(transcript_result, 'channel') and transcript_result.channel:
                    alternatives = transcript_result.channel.alternatives
                    
                    if alternatives and len(alternatives) > 0:
                        transcript = alternatives[0].transcript
                        confidence = alternatives[0].confidence if hasattr(alternatives[0], 'confidence') else 0.0
                        
                        if transcript:
                            logger.info(
                                f"[{call_sid}] STT (final): {transcript} "
                                f"(confidence: {confidence:.2f})"
                            )
                            
                            if self.on_transcript:
                                await self.on_transcript(
                                    transcript,
                                    True,  # is_final
                                    call_sid,
                                    confidence
                                )
            else:
                # Interim result
                if hasattr(transcript_result, 'channel') and transcript_result.channel:
                    alternatives = transcript_result.channel.alternatives
                    
                    if alternatives and len(alternatives) > 0:
                        transcript = alternatives[0].transcript
                        
                        if transcript and self.on_transcript:
                            await self.on_transcript(
                                transcript,
                                False,  # is_final
                                call_sid,
                                0.0  # confidence not available for interim
                            )
        
        except Exception as e:
            logger.error(f"Error processing transcript: {e}", exc_info=True)
    
    async def _on_error_received(
        self,
        error,
        call_sid: str
    ) -> None:
        """
        Handle error from Deepgram.
        
        Args:
            error: Error object from Deepgram
            call_sid: Call identifier
        """
        error_msg = str(error) if error else "Unknown error"
        logger.error(f"[{call_sid}] Deepgram error: {error_msg}")
        
        if self.on_error:
            await self.on_error(error_msg, call_sid)
    
    def _build_query_string(self, options: Dict) -> str:
        """Build query string from options dict."""
        return "&".join([f"{k}={v}" for k, v in options.items()])
    
    async def transcribe_audio_file(
        self,
        audio_file_path: str,
        language: str = "en-US"
    ) -> Optional[str]:
        """
        Transcribe a pre-recorded audio file (non-streaming).
        Useful for testing or batch processing.
        
        Args:
            audio_file_path: Path to audio file
            language: Language code
        
        Returns:
            Transcribed text or None
        """
        if not self.deepgram:
            logger.error("Deepgram not initialized")
            return None
        
        try:
            from deepgram import PrerecordedOptions, FileSource
            
            with open(audio_file_path, "rb") as audio:
                buffer_data = audio.read()
            
            payload: FileSource = {
                "buffer": buffer_data,
            }
            
            options = PrerecordedOptions(
                model="nova-2",
                smart_format=True,
                punctuate=True,
                language=language
            )
            
            response = await self.deepgram.listen.asyncprerecorded.v("1").transcribe_file(
                payload, options
            )
            
            transcript = response.results.channels[0].alternatives[0].transcript
            return transcript
                
        except Exception as e:
            logger.error(f"Failed to transcribe file: {e}", exc_info=True)
            return None


