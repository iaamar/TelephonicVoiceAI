"""
Configuration management using Pydantic settings.
Environment variables are loaded from .env file.
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Server Configuration
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, description="Server port")
    env: str = Field(default="development", description="Environment (development/production)")
    log_level: str = Field(default="INFO", description="Logging level")
    
    # Twilio Configuration
    twilio_account_sid: str = Field(default="", description="Twilio Account SID")
    twilio_auth_token: str = Field(default="", description="Twilio Auth Token")
    twilio_phone_number: str = Field(default="", description="Twilio Phone Number")
    
    # LiveKit Configuration
    livekit_api_key: str = Field(default="devkey", description="LiveKit API Key")
    livekit_api_secret: str = Field(default="secret", description="LiveKit API Secret")
    livekit_ws_url: str = Field(default="ws://localhost:7880", description="LiveKit WebSocket URL")
    
    # Deepgram (STT)
    deepgram_api_key: str = Field(default="", description="Deepgram API Key")
    
    # OpenAI (LLM)
    openai_api_key: str = Field(default="", description="OpenAI API Key")
    
    # ElevenLabs (TTS)
    elevenlabs_api_key: str = Field(default="", description="ElevenLabs API Key")
    
    # Redis (Optional)
    redis_url: Optional[str] = Field(default=None, description="Redis URL for distributed state")
    
    # Observability
    prometheus_port: int = Field(default=9090, description="Prometheus metrics port")
    
    # Performance Tuning
    max_concurrent_calls: int = Field(default=100, description="Maximum concurrent calls")
    stt_sample_rate: int = Field(default=16000, description="STT sample rate in Hz")
    tts_sample_rate: int = Field(default=16000, description="TTS sample rate in Hz")
    audio_chunk_size: int = Field(default=160, description="Audio chunk size in bytes")
    
    # Latency Targets (milliseconds)
    target_stt_latency: int = Field(default=150, description="Target STT latency in ms")
    target_llm_latency: int = Field(default=300, description="Target LLM latency in ms")
    target_tts_latency: int = Field(default=150, description="Target TTS latency in ms")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()

