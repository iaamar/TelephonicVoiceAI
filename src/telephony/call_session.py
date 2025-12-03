"""
Call session manager - orchestrates the complete call lifecycle.
Connects Twilio → LiveKit → AI Agent → TTS → Twilio.
"""

import logging
import asyncio
from typing import Optional, Dict
from fastapi import WebSocket

from .call_manager import CallManager, CallState
from ..media import LiveKitClient, TwilioMediaStreamHandler
from ..ai import VoiceAgent, AgentState


logger = logging.getLogger(__name__)


class CallSessionManager:
    """
    Manages complete call sessions from start to finish.
    Orchestrates: CallManager, LiveKit, WebSocket, and VoiceAgent.
    """
    
    def __init__(
        self,
        call_manager: CallManager,
        livekit_client: LiveKitClient
    ):
        """
        Initialize call session manager.
        
        Args:
            call_manager: Call state manager
            livekit_client: LiveKit client for rooms
        """
        self.call_manager = call_manager
        self.livekit_client = livekit_client
        
        # Active sessions: call_sid → session data
        self.active_sessions: Dict[str, Dict] = {}
        
        logger.info("CallSessionManager initialized")
    
    async def start_call_session(
        self,
        call_sid: str,
        websocket: WebSocket,
        caller_info: Optional[Dict] = None,
        websocket_already_accepted: bool = False
    ) -> bool:
        """
        Start a complete call session with agent.
        
        Args:
            call_sid: Call SID from Twilio
            websocket: WebSocket connection for media streaming
            caller_info: Optional caller information
        
        Returns:
            True if session started successfully
        """
        try:
            logger.info(f"Starting call session: {call_sid}")
            
            # 1. Create LiveKit room for this call
            room_name = f"call-{call_sid}"
            
            try:
                room = await self.livekit_client.create_room(
                    room_name=room_name,
                    max_participants=2,
                    metadata={"call_sid": call_sid}
                )
                logger.info(f"Created LiveKit room: {room_name}")
            except Exception as e:
                logger.error(f"Failed to create LiveKit room: {e}")
                return False
            
            # 2. Update call manager with room info
            await self.call_manager.set_livekit_room(call_sid, room_name)
            await self.call_manager.update_call_state(call_sid, CallState.IN_PROGRESS)
            
            # 3. Initialize Voice Agent
            agent = VoiceAgent(
                call_sid=call_sid,
                on_audio_output=self._on_agent_audio_output,
                on_state_change=self._on_agent_state_change,
                on_barge_in=self._on_agent_barge_in
            )
            
            # 4. Initialize Twilio Media Stream Handler
            media_handler = TwilioMediaStreamHandler(
                websocket=websocket,
                call_sid=call_sid,
                on_audio_callback=agent.process_audio,
                on_disconnect_callback=self._on_websocket_disconnect,
                websocket_already_accepted=websocket_already_accepted
            )
            
            # 5. Store session data
            self.active_sessions[call_sid] = {
                "agent": agent,
                "media_handler": media_handler,
                "room_name": room_name,
                "caller_info": caller_info,
                "start_time": asyncio.get_event_loop().time()
            }
            
            # 6. Start media stream handling in background (MUST start BEFORE agent)
            asyncio.create_task(media_handler.start())
            
            # 7. Wait for WebSocket to start processing and receive Twilio's "start" message
            # This typically takes 0.5-2 seconds after WebSocket connects
            await asyncio.sleep(1.5)
            
            # 8. Start agent (now the greeting can be sent)
            await agent.start()
            
            logger.info(f"Call session {call_sid} started successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error starting call session {call_sid}: {e}", exc_info=True)
            await self.end_call_session(call_sid)
            return False
    
    async def end_call_session(self, call_sid: str) -> None:
        """
        End a call session and cleanup resources.
        
        Args:
            call_sid: Call SID to end
        """
        logger.info(f"Ending call session: {call_sid}")
        
        if call_sid not in self.active_sessions:
            logger.debug(f"Call session {call_sid} already ended or not found")
            return
        
        # Remove from active sessions immediately to prevent duplicate cleanup
        session = self.active_sessions.pop(call_sid, None)
        if not session:
            logger.debug(f"Call session {call_sid} was already removed")
            return
        
        try:
            # 1. Stop agent
            agent = session.get("agent")
            if agent:
                try:
                    await agent.stop()
                except Exception as e:
                    logger.error(f"Error stopping agent: {e}")
            
            # 2. Close media stream
            media_handler = session.get("media_handler")
            if media_handler:
                try:
                    await media_handler.close()
                except Exception as e:
                    logger.error(f"Error closing media handler: {e}")
            
            # 3. Delete LiveKit room
            room_name = session.get("room_name")
            if room_name:
                try:
                    await self.livekit_client.delete_room(room_name)
                except Exception as e:
                    # Room might already be deleted or not exist - this is okay
                    logger.debug(f"Could not delete room {room_name}: {e}")
            
            # 4. Update call manager
            try:
                await self.call_manager.end_call(call_sid)
            except Exception as e:
                logger.error(f"Error updating call manager: {e}")
            
            logger.info(f"Call session {call_sid} ended successfully")
            
        except Exception as e:
            logger.error(f"Error ending call session {call_sid}: {e}", exc_info=True)
    
    async def _on_agent_audio_output(
        self,
        audio_data: str,
        call_sid: str
    ) -> None:
        """
        Callback when agent generates audio to send to caller.
        
        Args:
            audio_data: Base64-encoded mu-law audio
            call_sid: Call identifier
        """
        if call_sid not in self.active_sessions:
            return
        
        session = self.active_sessions[call_sid]
        media_handler = session.get("media_handler")
        
        if media_handler:
            await media_handler.send_audio(audio_data)
    
    async def _on_agent_state_change(
        self,
        call_sid: str,
        old_state: AgentState,
        new_state: AgentState
    ) -> None:
        """
        Callback when agent state changes.
        
        Args:
            call_sid: Call identifier
            old_state: Previous agent state
            new_state: New agent state
        """
        logger.info(f"Agent {call_sid} state change: {old_state} → {new_state}")
        
        # Update call manager based on agent state
        if new_state == AgentState.ENDED:
            await self.end_call_session(call_sid)
    
    async def _on_agent_barge_in(self, call_sid: str) -> None:
        """
        Callback when caller interrupts the agent (barge-in).
        
        Args:
            call_sid: Call identifier
        """
        logger.info(f"🛑 Barge-in callback for call {call_sid}")
        
        if call_sid not in self.active_sessions:
            return
        
        session = self.active_sessions[call_sid]
        media_handler = session.get("media_handler")
        
        if media_handler:
            # Clear Twilio's audio buffer to stop playback immediately
            await media_handler.clear_audio_buffer()
    
    async def _on_websocket_disconnect(self, call_sid: str) -> None:
        """
        Callback when WebSocket disconnects.
        
        Args:
            call_sid: Call identifier
        """
        logger.info(f"WebSocket disconnected for call {call_sid}")
        await self.end_call_session(call_sid)
    
    def get_active_session_count(self) -> int:
        """Get number of active call sessions."""
        return len(self.active_sessions)
    
    def get_session_info(self, call_sid: str) -> Optional[Dict]:
        """
        Get information about a specific session.
        
        Args:
            call_sid: Call identifier
        
        Returns:
            Session info dict or None
        """
        if call_sid not in self.active_sessions:
            return None
        
        session = self.active_sessions[call_sid]
        agent = session.get("agent")
        
        return {
            "call_sid": call_sid,
            "room_name": session.get("room_name"),
            "caller_info": session.get("caller_info"),
            "agent_metrics": agent.get_metrics() if agent else None,
            "duration_seconds": asyncio.get_event_loop().time() - session.get("start_time", 0)
        }
    
    def get_all_sessions_info(self) -> list:
        """Get information about all active sessions."""
        return [
            self.get_session_info(call_sid)
            for call_sid in self.active_sessions.keys()
        ]


