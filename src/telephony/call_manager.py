"""
Call state management for tracking active calls and their lifecycle.
"""

import asyncio
import logging
from datetime import datetime
from typing import Dict, Optional
from enum import Enum
from dataclasses import dataclass, field


logger = logging.getLogger(__name__)


class CallState(str, Enum):
    """Call lifecycle states."""
    INITIATED = "initiated"
    RINGING = "ringing"
    CONNECTED = "connected"
    IN_PROGRESS = "in_progress"
    ENDED = "ended"
    FAILED = "failed"


@dataclass
class CallSession:
    """Represents an active call session."""
    call_sid: str
    from_number: str
    to_number: str
    state: CallState
    livekit_room_name: Optional[str] = None
    start_time: datetime = field(default_factory=datetime.utcnow)
    end_time: Optional[datetime] = None
    metadata: Dict = field(default_factory=dict)
    
    @property
    def duration_seconds(self) -> float:
        """Calculate call duration in seconds."""
        end = self.end_time or datetime.utcnow()
        return (end - self.start_time).total_seconds()


class CallManager:
    """
    Manages call state and lifecycle for all active calls.
    Thread-safe for concurrent call handling.
    """
    
    def __init__(self):
        self._calls: Dict[str, CallSession] = {}
        self._lock = asyncio.Lock()
        
    async def create_call(
        self,
        call_sid: str,
        from_number: str,
        to_number: str,
        metadata: Optional[Dict] = None
    ) -> CallSession:
        """Create and register a new call session."""
        async with self._lock:
            if call_sid in self._calls:
                logger.warning(f"Call {call_sid} already exists")
                return self._calls[call_sid]
            
            call = CallSession(
                call_sid=call_sid,
                from_number=from_number,
                to_number=to_number,
                state=CallState.INITIATED,
                metadata=metadata or {}
            )
            self._calls[call_sid] = call
            logger.info(f"Created call session: {call_sid} from {from_number}")
            return call
    
    async def update_call_state(self, call_sid: str, state: CallState) -> None:
        """Update the state of an existing call."""
        async with self._lock:
            if call_sid not in self._calls:
                logger.error(f"Call {call_sid} not found")
                return
            
            old_state = self._calls[call_sid].state
            self._calls[call_sid].state = state
            
            if state == CallState.ENDED:
                self._calls[call_sid].end_time = datetime.utcnow()
            
            logger.info(f"Call {call_sid} state: {old_state} → {state}")
    
    async def set_livekit_room(self, call_sid: str, room_name: str) -> None:
        """Associate a LiveKit room with a call."""
        async with self._lock:
            if call_sid in self._calls:
                self._calls[call_sid].livekit_room_name = room_name
                logger.info(f"Call {call_sid} → LiveKit room: {room_name}")
    
    async def get_call(self, call_sid: str) -> Optional[CallSession]:
        """Retrieve a call session by SID."""
        async with self._lock:
            return self._calls.get(call_sid)
    
    async def end_call(self, call_sid: str) -> None:
        """Mark a call as ended and clean up."""
        await self.update_call_state(call_sid, CallState.ENDED)
        
        # Optional: Remove from active calls after some time
        # For now, keep for metrics and debugging
    
    async def get_active_calls_count(self) -> int:
        """Get count of active calls (not ended or failed)."""
        async with self._lock:
            return sum(
                1 for call in self._calls.values()
                if call.state not in [CallState.ENDED, CallState.FAILED]
            )
    
    async def get_all_calls(self) -> Dict[str, CallSession]:
        """Get all call sessions (for debugging/monitoring)."""
        async with self._lock:
            return self._calls.copy()


