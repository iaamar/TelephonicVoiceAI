"""
Text-to-Speech client using ElevenLabs.
Generates natural-sounding speech for AI agent responses.
"""

import logging
import asyncio
from typing import Optional, AsyncIterator
import httpx
from elevenlabs import Voice, VoiceSettings, generate, stream

from ..config import settings


logger = logging.getLogger(__name__)


class TTSClient:
    """
    Text-to-Speech client using ElevenLabs API.
    Supports both streaming and non-streaming generation.
    """
    
    # Voice IDs (ElevenLabs pre-made voices)
    VOICES = {
        "rachel": "21m00Tcm4TlvDq8ikWAM",  # American female
        "adam": "pNInz6obpgDQGcFmaJgB",    # American male
        "bella": "EXAVITQu4vr4xnSDxMaL",   # American female (soft)
        "antoni": "ErXwobaYiN019PkySvjV",  # American male (well-rounded)
        "elli": "MF3mGyEYCl7XYWbV9V6O",    # American female (emotional)
        "josh": "TxGEqnHWrfWFTfGW9XjX",    # American male (deep)
    }
    
    def __init__(self, default_voice: str = "rachel"):
        """
        Initialize ElevenLabs TTS client.
        
        Args:
            default_voice: Default voice to use (name from VOICES dict)
        """
        self.api_key = settings.elevenlabs_api_key
        self.default_voice = default_voice
        
        if not self.api_key:
            logger.warning("ElevenLabs API key not configured")
        else:
            logger.info(f"ElevenLabs TTS client initialized (voice: {default_voice})")
    
    async def generate_speech(
        self,
        text: str,
        voice: Optional[str] = None,
        stability: float = 0.5,
        similarity_boost: float = 0.75,
        optimize_streaming_latency: int = 3,
    ) -> Optional[bytes]:
        """
        Generate speech from text (non-streaming).
        
        Args:
            text: Text to convert to speech
            voice: Voice name (from VOICES dict) or None for default
            stability: Voice stability (0-1)
            similarity_boost: Voice similarity boost (0-1)
            optimize_streaming_latency: Optimization level (0-4, higher = lower quality but faster)
        
        Returns:
            Audio bytes (MP3 format) or None on error
        """
        if not self.api_key or not text.strip():
            return None
        
        voice_id = self.VOICES.get(voice or self.default_voice)
        if not voice_id:
            logger.error(f"Unknown voice: {voice}")
            return None
        
        try:
            audio = generate(
                text=text,
                voice=Voice(
                    voice_id=voice_id,
                    settings=VoiceSettings(
                        stability=stability,
                        similarity_boost=similarity_boost,
                        use_speaker_boost=False  # Disable for speed
                    )
                ),
                model="eleven_turbo_v2_5",  # Fastest model available
                api_key=self.api_key,
                output_format="pcm_16000"  # Request PCM 16kHz format for easier processing
            )
            
            logger.info(f"Generated speech: {len(text)} chars → audio")
            return audio
            
        except Exception as e:
            logger.error(f"Failed to generate speech: {e}", exc_info=True)
            return None
    
    async def generate_speech_streaming(
        self,
        text: str,
        voice: Optional[str] = None,
        stability: float = 0.4,  # Lower for faster generation
        similarity_boost: float = 0.6,  # Lower for faster generation
    ) -> AsyncIterator[bytes]:
        """
        Generate speech from text with streaming (lower latency).
        Yields audio chunks as they're generated.
        
        Args:
            text: Text to convert to speech
            voice: Voice name or None for default
            stability: Voice stability (0-1)
            similarity_boost: Voice similarity boost (0-1)
        
        Yields:
            Audio chunks (bytes)
        """
        if not self.api_key or not text.strip():
            return
        
        voice_id = self.VOICES.get(voice or self.default_voice)
        if not voice_id:
            logger.error(f"Unknown voice: {voice}")
            return
        
        try:
            logger.info(f"Streaming TTS: {text[:50]}...")
            
            # Use the synchronous stream function which is faster for real-time
            # Note: elevenlabs.stream() is actually synchronous despite the name
            audio_stream = stream(
                text=text,
                voice=Voice(
                    voice_id=voice_id,
                    settings=VoiceSettings(
                        stability=stability,
                        similarity_boost=similarity_boost,
                    )
                ),
                model="eleven_turbo_v2_5",  # Fastest model
                api_key=self.api_key,
            )
            
            # Stream audio chunks - convert sync iterator to async
            for chunk in audio_stream:
                if chunk:
                    yield chunk
                    await asyncio.sleep(0)  # Yield control to event loop
                    
        except Exception as e:
            logger.error(f"Failed to stream speech: {e}", exc_info=True)
    
    async def generate_speech_http(
        self,
        text: str,
        voice: Optional[str] = None,
        optimize_latency: int = 3
    ) -> Optional[bytes]:
        """
        Generate speech using raw HTTP API (for more control).
        
        Args:
            text: Text to synthesize
            voice: Voice name
            optimize_latency: Latency optimization (0-4)
        
        Returns:
            MP3 audio bytes or None
        """
        if not self.api_key or not text.strip():
            return None
        
        voice_id = self.VOICES.get(voice or self.default_voice)
        if not voice_id:
            return None
        
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
        
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": self.api_key
        }
        
        data = {
            "text": text,
            "model_id": "eleven_turbo_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            },
            "optimize_streaming_latency": optimize_latency
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(url, json=data, headers=headers)
                
                if response.status_code == 200:
                    return response.content
                else:
                    logger.error(f"TTS API error: {response.status_code} - {response.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"HTTP TTS error: {e}", exc_info=True)
            return None
    
    async def list_available_voices(self) -> list:
        """
        List all available voices from ElevenLabs.
        
        Returns:
            List of voice metadata dicts
        """
        if not self.api_key:
            return []
        
        url = "https://api.elevenlabs.io/v1/voices"
        headers = {"xi-api-key": self.api_key}
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers)
                
                if response.status_code == 200:
                    data = response.json()
                    return data.get("voices", [])
                else:
                    logger.error(f"Failed to list voices: {response.status_code}")
                    return []
                    
        except Exception as e:
            logger.error(f"Error listing voices: {e}")
            return []
    
    def get_voice_id(self, voice_name: str) -> Optional[str]:
        """
        Get voice ID from voice name.
        
        Args:
            voice_name: Name of voice
        
        Returns:
            Voice ID or None
        """
        return self.VOICES.get(voice_name.lower())
    
    @staticmethod
    def estimate_audio_duration(text: str, words_per_minute: int = 150) -> float:
        """
        Estimate audio duration from text.
        
        Args:
            text: Text to speak
            words_per_minute: Speaking rate
        
        Returns:
            Estimated duration in seconds
        """
        word_count = len(text.split())
        duration = (word_count / words_per_minute) * 60
        return duration


