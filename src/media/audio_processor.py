"""
Audio processing utilities for format conversion and buffering.
Handles mu-law → PCM → opus conversions for Twilio ↔ LiveKit.
"""

import logging
try:
    import audioop
except ModuleNotFoundError:
    # Python 3.13+ removed audioop, use audioop-lts
    import audioop_lts as audioop
import base64
from typing import Optional
from collections import deque

from ..config import settings


logger = logging.getLogger(__name__)


class AudioProcessor:
    """
    Processes audio streams between Twilio and LiveKit.
    Handles format conversion, resampling, and buffering.
    """
    
    # Audio format constants
    TWILIO_SAMPLE_RATE = 8000  # Twilio uses 8kHz mu-law
    TARGET_SAMPLE_RATE = settings.stt_sample_rate  # Target for STT (16kHz typically)
    TWILIO_CHUNK_SIZE = 160  # 20ms at 8kHz
    
    def __init__(self, buffer_size: int = 100):
        """
        Initialize audio processor.
        
        Args:
            buffer_size: Maximum number of audio chunks to buffer
        """
        self.buffer: deque = deque(maxlen=buffer_size)
        self.total_bytes_processed = 0
        
    def decode_mulaw(self, mulaw_data: bytes) -> bytes:
        """
        Decode mu-law audio to linear PCM.
        
        Args:
            mulaw_data: Raw mu-law encoded audio bytes
        
        Returns:
            16-bit linear PCM audio bytes
        """
        try:
            # Convert mu-law to 16-bit linear PCM
            pcm_data = audioop.ulaw2lin(mulaw_data, 2)  # 2 = 16-bit
            return pcm_data
            
        except Exception as e:
            logger.error(f"Failed to decode mu-law: {e}")
            return b''
    
    def encode_mulaw(self, pcm_data: bytes) -> bytes:
        """
        Encode linear PCM to mu-law for Twilio.
        
        Args:
            pcm_data: 16-bit linear PCM audio bytes
        
        Returns:
            mu-law encoded audio bytes
        """
        try:
            mulaw_data = audioop.lin2ulaw(pcm_data, 2)  # 2 = 16-bit
            return mulaw_data
            
        except Exception as e:
            logger.error(f"Failed to encode mu-law: {e}")
            return b''
    
    def resample(
        self,
        audio_data: bytes,
        from_rate: int,
        to_rate: int
    ) -> bytes:
        """
        Resample audio from one sample rate to another.
        
        Args:
            audio_data: Audio bytes to resample
            from_rate: Source sample rate (Hz)
            to_rate: Target sample rate (Hz)
        
        Returns:
            Resampled audio bytes
        """
        try:
            if from_rate == to_rate:
                return audio_data
            
            # Use audioop.ratecv for resampling
            resampled, _ = audioop.ratecv(
                audio_data,
                2,  # 16-bit samples
                1,  # mono channel
                from_rate,
                to_rate,
                None  # no state (for real-time, might need to maintain state)
            )
            return resampled
            
        except Exception as e:
            logger.error(f"Failed to resample audio: {e}")
            return b''
    
    def process_twilio_audio(self, mulaw_base64: str) -> Optional[bytes]:
        """
        Process audio chunk from Twilio Media Stream.
        Decodes from base64 mu-law and converts to PCM.
        
        Args:
            mulaw_base64: Base64-encoded mu-law audio from Twilio
        
        Returns:
            Processed PCM audio bytes ready for STT/processing
        """
        try:
            # Decode base64
            mulaw_data = base64.b64decode(mulaw_base64)
            
            # Decode mu-law to PCM
            pcm_data = self.decode_mulaw(mulaw_data)
            
            # Resample if needed (8kHz → 16kHz for better STT)
            if self.TARGET_SAMPLE_RATE != self.TWILIO_SAMPLE_RATE:
                pcm_data = self.resample(
                    pcm_data,
                    self.TWILIO_SAMPLE_RATE,
                    self.TARGET_SAMPLE_RATE
                )
            
            self.total_bytes_processed += len(pcm_data)
            return pcm_data
            
        except Exception as e:
            logger.error(f"Failed to process Twilio audio: {e}")
            return None
    
    def process_tts_audio(self, pcm_data: bytes, sample_rate: int = 16000) -> str:
        """
        Process TTS output for sending to Twilio.
        Converts PCM to mu-law and encodes as base64.
        
        Args:
            pcm_data: PCM audio bytes from TTS (16-bit, mono)
            sample_rate: Sample rate of input PCM (default: 16000)
        
        Returns:
            Base64-encoded mu-law audio for Twilio
        """
        try:
            # Ensure data length is even (16-bit samples)
            if len(pcm_data) % 2 != 0:
                pcm_data = pcm_data[:-1]  # Trim last byte if odd
            
            # Resample if needed (TTS output → 8kHz for Twilio)
            if sample_rate != self.TWILIO_SAMPLE_RATE:
                pcm_data = self.resample(
                    pcm_data,
                    sample_rate,
                    self.TWILIO_SAMPLE_RATE
                )
            
            # Ensure resampled data is also even length
            if len(pcm_data) % 2 != 0:
                pcm_data = pcm_data[:-1]
            
            # Encode to mu-law
            mulaw_data = self.encode_mulaw(pcm_data)
            
            # Encode as base64
            mulaw_base64 = base64.b64encode(mulaw_data).decode('utf-8')
            
            return mulaw_base64
            
        except Exception as e:
            logger.error(f"Failed to process TTS audio: {e}")
            return ''
    
    def add_to_buffer(self, audio_data: bytes) -> None:
        """
        Add processed audio chunk to buffer.
        
        Args:
            audio_data: Audio bytes to buffer
        """
        self.buffer.append(audio_data)
    
    def get_buffered_audio(self, clear: bool = False) -> bytes:
        """
        Get all buffered audio as single byte string.
        
        Args:
            clear: Whether to clear buffer after retrieving
        
        Returns:
            Concatenated audio bytes
        """
        audio = b''.join(self.buffer)
        if clear:
            self.buffer.clear()
        return audio
    
    def clear_buffer(self) -> None:
        """Clear the audio buffer."""
        self.buffer.clear()
    
    def detect_silence(
        self,
        audio_data: bytes,
        threshold: int = 500,
        sample_width: int = 2
    ) -> bool:
        """
        Detect if audio chunk contains mostly silence.
        Useful for voice activity detection (VAD).
        
        Args:
            audio_data: PCM audio bytes
            threshold: RMS threshold for silence detection
            sample_width: Bytes per sample (2 for 16-bit)
        
        Returns:
            True if audio is below silence threshold
        """
        try:
            rms = audioop.rms(audio_data, sample_width)
            return rms < threshold
            
        except Exception as e:
            logger.error(f"Failed to detect silence: {e}")
            return False
    
    def get_stats(self) -> dict:
        """
        Get audio processing statistics.
        
        Returns:
            Dictionary with processing stats
        """
        return {
            "total_bytes_processed": self.total_bytes_processed,
            "buffer_size": len(self.buffer),
            "buffer_duration_ms": len(self.buffer) * 20,  # Assuming 20ms chunks
        }

