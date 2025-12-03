"""
Health check utilities for monitoring service availability.
Checks external dependencies and system resources.
"""

import logging
import asyncio
from typing import Dict, Optional
from datetime import datetime, timezone
import httpx

from ..config import settings


logger = logging.getLogger(__name__)


class HealthChecker:
    """
    Performs health checks on external services and system components.
    """
    
    def __init__(self):
        """Initialize health checker."""
        self.last_check_results: Dict[str, Dict] = {}
        self.check_interval = 30  # seconds
        
    async def check_deepgram(self) -> Dict:
        """
        Check Deepgram API health.
        
        Returns:
            Health status dict
        """
        if not settings.deepgram_api_key:
            return {
                "service": "deepgram",
                "status": "unconfigured",
                "available": False,
                "message": "API key not configured"
            }
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    "https://api.deepgram.com/v1/projects",
                    headers={"Authorization": f"Token {settings.deepgram_api_key}"}
                )
                
                if response.status_code == 200:
                    return {
                        "service": "deepgram",
                        "status": "healthy",
                        "available": True,
                        "response_time_ms": response.elapsed.total_seconds() * 1000
                    }
                else:
                    return {
                        "service": "deepgram",
                        "status": "error",
                        "available": False,
                        "status_code": response.status_code
                    }
        
        except Exception as e:
            return {
                "service": "deepgram",
                "status": "error",
                "available": False,
                "error": str(e)
            }
    
    async def check_openai(self) -> Dict:
        """
        Check OpenAI API health.
        
        Returns:
            Health status dict
        """
        if not settings.openai_api_key:
            return {
                "service": "openai",
                "status": "unconfigured",
                "available": False,
                "message": "API key not configured"
            }
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    "https://api.openai.com/v1/models",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"}
                )
                
                if response.status_code == 200:
                    return {
                        "service": "openai",
                        "status": "healthy",
                        "available": True,
                        "response_time_ms": response.elapsed.total_seconds() * 1000
                    }
                else:
                    return {
                        "service": "openai",
                        "status": "error",
                        "available": False,
                        "status_code": response.status_code
                    }
        
        except Exception as e:
            return {
                "service": "openai",
                "status": "error",
                "available": False,
                "error": str(e)
            }
    
    async def check_elevenlabs(self) -> Dict:
        """
        Check ElevenLabs API health.
        
        Returns:
            Health status dict
        """
        if not settings.elevenlabs_api_key:
            return {
                "service": "elevenlabs",
                "status": "unconfigured",
                "available": False,
                "message": "API key not configured"
            }
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    "https://api.elevenlabs.io/v1/voices",
                    headers={"xi-api-key": settings.elevenlabs_api_key}
                )
                
                if response.status_code == 200:
                    return {
                        "service": "elevenlabs",
                        "status": "healthy",
                        "available": True,
                        "response_time_ms": response.elapsed.total_seconds() * 1000
                    }
                else:
                    return {
                        "service": "elevenlabs",
                        "status": "error",
                        "available": False,
                        "status_code": response.status_code
                    }
        
        except Exception as e:
            return {
                "service": "elevenlabs",
                "status": "error",
                "available": False,
                "error": str(e)
            }
    
    async def check_livekit(self) -> Dict:
        """
        Check LiveKit server health.
        
        Returns:
            Health status dict
        """
        try:
            # Try to connect to LiveKit WebSocket
            url = settings.livekit_ws_url.replace("ws://", "http://").replace("wss://", "https://")
            
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(url)
                
                return {
                    "service": "livekit",
                    "status": "reachable",
                    "available": True,
                    "url": settings.livekit_ws_url
                }
        
        except Exception as e:
            return {
                "service": "livekit",
                "status": "unreachable",
                "available": False,
                "error": str(e),
                "url": settings.livekit_ws_url
            }
    
    async def check_all(self) -> Dict:
        """
        Check all services in parallel.
        
        Returns:
            Dictionary with all health statuses
        """
        start_time = datetime.now(timezone.utc)
        
        # Run all checks in parallel
        results = await asyncio.gather(
            self.check_deepgram(),
            self.check_openai(),
            self.check_elevenlabs(),
            self.check_livekit(),
            return_exceptions=True
        )
        
        end_time = datetime.now(timezone.utc)
        duration_ms = (end_time - start_time).total_seconds() * 1000
        
        # Build result dict
        health = {
            "timestamp": start_time.isoformat(),
            "duration_ms": duration_ms,
            "services": {}
        }
        
        service_names = ["deepgram", "openai", "elevenlabs", "livekit"]
        
        for name, result in zip(service_names, results):
            if isinstance(result, Exception):
                health["services"][name] = {
                    "status": "error",
                    "available": False,
                    "error": str(result)
                }
            else:
                health["services"][name] = result
        
        # Overall health
        all_available = all(
            svc.get("available", False)
            for svc in health["services"].values()
        )
        
        health["overall_status"] = "healthy" if all_available else "degraded"
        health["available_services"] = sum(
            1 for svc in health["services"].values()
            if svc.get("available", False)
        )
        health["total_services"] = len(health["services"])
        
        # Store results
        self.last_check_results = health
        
        logger.info(
            f"Health check complete: {health['available_services']}/{health['total_services']} "
            f"services available ({duration_ms:.0f}ms)"
        )
        
        return health
    
    async def start_periodic_checks(self, interval: int = 60) -> None:
        """
        Start periodic health checks in background.
        
        Args:
            interval: Check interval in seconds
        """
        logger.info(f"Starting periodic health checks (interval: {interval}s)")
        
        while True:
            try:
                await self.check_all()
                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                logger.info("Periodic health checks stopped")
                break
            except Exception as e:
                logger.error(f"Error in periodic health check: {e}")
                await asyncio.sleep(interval)


# Global instance
health_checker = HealthChecker()

