"""
LiveKit client for room management and real-time audio streaming.
Handles room creation, participant tokens, and audio track management.
"""

import logging
import asyncio
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

from livekit import api
from livekit.api import room_service

from ..config import settings


logger = logging.getLogger(__name__)


class LiveKitClient:
    """
    Manages LiveKit rooms and participant tokens for voice calls.
    Each call gets its own isolated LiveKit room.
    """
    
    def __init__(self):
        """Initialize LiveKit API client."""
        self.api_key = settings.livekit_api_key
        self.api_secret = settings.livekit_api_secret
        self.ws_url = settings.livekit_ws_url
        self._room_service = None
        self._session = None
        
        logger.info("LiveKit client initialized")
    
    async def _get_room_service(self):
        """Get or create room service instance with aiohttp session."""
        if self._room_service is None:
            import aiohttp
            if self._session is None:
                self._session = aiohttp.ClientSession()
            self._room_service = room_service.RoomService(
                self._session,
                self.ws_url,
                self.api_key,
                self.api_secret
            )
        return self._room_service
    
    @property
    def room_service(self):
        """Synchronous access to room service (for backwards compatibility)."""
        # Note: This won't work without an event loop running
        # Prefer using _get_room_service() in async contexts
        if self._room_service is None:
            raise RuntimeError("Room service not initialized. Call await _get_room_service() first.")
        return self._room_service
    
    async def create_room(
        self,
        room_name: str,
        max_participants: int = 2,
        empty_timeout: int = 300,
        metadata: Optional[Dict] = None
    ) -> Any:
        """
        Create a new LiveKit room for a call.
        
        Args:
            room_name: Unique room identifier (use call_sid)
            max_participants: Maximum number of participants (default: 2 - caller + agent)
            empty_timeout: Seconds before empty room is deleted (default: 5min)
            metadata: Optional room metadata
        
        Returns:
            LiveKit Room object
        """
        try:
            # Get room service
            svc = await self._get_room_service()
            
            # Create room with configuration
            room = await svc.create_room(
                api.CreateRoomRequest(
                    name=room_name,
                    empty_timeout=empty_timeout,
                    max_participants=max_participants,
                    metadata=str(metadata) if metadata else None
                )
            )
            
            logger.info(f"Created LiveKit room: {room_name}")
            return room
            
        except Exception as e:
            logger.error(f"Failed to create room {room_name}: {e}", exc_info=True)
            raise
    
    async def delete_room(self, room_name: str) -> None:
        """
        Delete a LiveKit room after call ends.
        
        Args:
            room_name: Room name to delete
        """
        try:
            svc = await self._get_room_service()
            await svc.delete_room(
                api.DeleteRoomRequest(room=room_name)
            )
            logger.info(f"Deleted LiveKit room: {room_name}")
            
        except Exception as e:
            logger.error(f"Failed to delete room {room_name}: {e}", exc_info=True)
    
    def generate_participant_token(
        self,
        room_name: str,
        participant_identity: str,
        participant_name: Optional[str] = None,
        can_publish: bool = True,
        can_subscribe: bool = True,
        can_publish_data: bool = True,
        ttl_seconds: int = 3600
    ) -> str:
        """
        Generate access token for a participant to join a room.
        
        Args:
            room_name: Room to join
            participant_identity: Unique participant ID
            participant_name: Display name (optional)
            can_publish: Allow publishing audio/video tracks
            can_subscribe: Allow subscribing to tracks
            can_publish_data: Allow publishing data messages
            ttl_seconds: Token validity duration (default: 1 hour)
        
        Returns:
            JWT token string
        """
        try:
            token = api.AccessToken(self.api_key, self.api_secret)
            
            # Set token grants
            token.with_identity(participant_identity)
            if participant_name:
                token.with_name(participant_name)
            
            token.with_grants(api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=can_publish,
                can_subscribe=can_subscribe,
                can_publish_data=can_publish_data
            ))
            
            # Set token TTL
            token.with_ttl(timedelta(seconds=ttl_seconds))
            
            jwt_token = token.to_jwt()
            logger.info(f"Generated token for {participant_identity} in room {room_name}")
            
            return jwt_token
            
        except Exception as e:
            logger.error(f"Failed to generate token: {e}", exc_info=True)
            raise
    
    async def list_participants(self, room_name: str) -> list:
        """
        List all participants in a room.
        
        Args:
            room_name: Room name
        
        Returns:
            List of participant info
        """
        try:
            svc = await self._get_room_service()
            participants = await svc.list_participants(
                api.ListParticipantsRequest(room=room_name)
            )
            return participants.participants
            
        except Exception as e:
            logger.error(f"Failed to list participants in {room_name}: {e}", exc_info=True)
            return []
    
    async def remove_participant(
        self,
        room_name: str,
        participant_identity: str
    ) -> None:
        """
        Remove a participant from a room.
        
        Args:
            room_name: Room name
            participant_identity: Participant ID to remove
        """
        try:
            svc = await self._get_room_service()
            await svc.remove_participant(
                api.RoomParticipantIdentity(
                    room=room_name,
                    identity=participant_identity
                )
            )
            logger.info(f"Removed {participant_identity} from room {room_name}")
            
        except Exception as e:
            logger.error(f"Failed to remove participant: {e}", exc_info=True)
    
    async def get_room(self, room_name: str) -> Optional[Any]:
        """
        Get room information.
        
        Args:
            room_name: Room name
        
        Returns:
            Room object or None if not found
        """
        try:
            svc = await self._get_room_service()
            rooms = await svc.list_rooms(
                api.ListRoomsRequest(names=[room_name])
            )
            
            if rooms.rooms:
                return rooms.rooms[0]
            return None
            
        except Exception as e:
            logger.error(f"Failed to get room {room_name}: {e}", exc_info=True)
            return None
    
    async def update_room_metadata(
        self,
        room_name: str,
        metadata: Dict
    ) -> None:
        """
        Update room metadata (e.g., call status, metrics).
        
        Args:
            room_name: Room name
            metadata: Metadata dictionary
        """
        try:
            svc = await self._get_room_service()
            await svc.update_room_metadata(
                api.UpdateRoomMetadataRequest(
                    room=room_name,
                    metadata=str(metadata)
                )
            )
            logger.info(f"Updated metadata for room {room_name}")
            
        except Exception as e:
            logger.error(f"Failed to update room metadata: {e}", exc_info=True)
    
    def get_ws_url_for_token(self, token: str) -> str:
        """
        Get WebSocket URL with embedded token for client connection.
        
        Args:
            token: JWT token
        
        Returns:
            WebSocket URL with token parameter
        """
        # Remove protocol and add token
        base_url = self.ws_url.replace("ws://", "").replace("wss://", "")
        protocol = "wss" if settings.env == "production" else "ws"
        
        return f"{protocol}://{base_url}?access_token={token}"


# Global instance
livekit_client = LiveKitClient()

