"""
Advanced latency tracking for detailed performance analysis.
Tracks every stage of the conversation pipeline with timestamps.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional
from collections import defaultdict


logger = logging.getLogger(__name__)


@dataclass
class PipelineStage:
    """Single pipeline stage timing."""
    name: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    
    @property
    def duration_ms(self) -> float:
        """Calculate duration in milliseconds."""
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds() * 1000
        return 0.0
    
    def __repr__(self) -> str:
        return f"{self.name}: {self.duration_ms:.1f}ms"


@dataclass
class ConversationTurn:
    """Complete conversation turn with all pipeline stages."""
    turn_number: int
    call_sid: str
    user_transcript: str = ""
    agent_response: str = ""
    
    # Pipeline stages
    audio_received: Optional[datetime] = None
    stt_start: Optional[datetime] = None
    stt_end: Optional[datetime] = None
    knowledge_start: Optional[datetime] = None
    knowledge_end: Optional[datetime] = None
    llm_start: Optional[datetime] = None
    llm_end: Optional[datetime] = None
    tts_start: Optional[datetime] = None
    tts_end: Optional[datetime] = None
    audio_sent: Optional[datetime] = None
    
    # Flags
    used_knowledge_base: bool = False
    barge_in_detected: bool = False
    had_errors: bool = False
    
    @property
    def total_latency_ms(self) -> float:
        """Total latency from audio received to audio sent."""
        if self.audio_received and self.audio_sent:
            return (self.audio_sent - self.audio_received).total_seconds() * 1000
        return 0.0
    
    @property
    def stt_latency_ms(self) -> float:
        """STT processing latency."""
        if self.stt_start and self.stt_end:
            return (self.stt_end - self.stt_start).total_seconds() * 1000
        return 0.0
    
    @property
    def knowledge_latency_ms(self) -> float:
        """Knowledge retrieval latency."""
        if self.knowledge_start and self.knowledge_end:
            return (self.knowledge_end - self.knowledge_start).total_seconds() * 1000
        return 0.0
    
    @property
    def llm_latency_ms(self) -> float:
        """LLM processing latency."""
        if self.llm_start and self.llm_end:
            return (self.llm_end - self.llm_start).total_seconds() * 1000
        return 0.0
    
    @property
    def tts_latency_ms(self) -> float:
        """TTS generation latency."""
        if self.tts_start and self.tts_end:
            return (self.tts_end - self.tts_start).total_seconds() * 1000
        return 0.0
    
    def get_breakdown(self) -> Dict:
        """Get detailed latency breakdown."""
        return {
            'turn': self.turn_number,
            'total_ms': self.total_latency_ms,
            'stt_ms': self.stt_latency_ms,
            'knowledge_ms': self.knowledge_latency_ms if self.used_knowledge_base else 0,
            'llm_ms': self.llm_latency_ms,
            'tts_ms': self.tts_latency_ms,
            'used_kb': self.used_knowledge_base,
            'barge_in': self.barge_in_detected,
            'errors': self.had_errors
        }


class LatencyTracker:
    """
    Tracks latency across all calls and conversation turns.
    Provides detailed analytics and percentile calculations.
    """
    
    def __init__(self):
        """Initialize latency tracker."""
        # Per-call tracking: call_sid → list of turns
        self.call_turns: Dict[str, List[ConversationTurn]] = defaultdict(list)
        
        # Current turn being tracked: call_sid → ConversationTurn
        self.active_turns: Dict[str, ConversationTurn] = {}
        
        # Global aggregates
        self.total_turns = 0
        
        logger.info("LatencyTracker initialized")
    
    def start_turn(self, call_sid: str, turn_number: int) -> ConversationTurn:
        """
        Start tracking a new conversation turn.
        
        Args:
            call_sid: Call identifier
            turn_number: Turn number (1-indexed)
        
        Returns:
            ConversationTurn object
        """
        turn = ConversationTurn(
            turn_number=turn_number,
            call_sid=call_sid,
            audio_received=datetime.now(timezone.utc)
        )
        
        self.active_turns[call_sid] = turn
        return turn
    
    def mark_stt_start(self, call_sid: str):
        """Mark STT processing start."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].stt_start = datetime.now(timezone.utc)
    
    def mark_stt_end(self, call_sid: str, transcript: str):
        """Mark STT processing end."""
        if call_sid in self.active_turns:
            turn = self.active_turns[call_sid]
            turn.stt_end = datetime.now(timezone.utc)
            turn.user_transcript = transcript
    
    def mark_knowledge_start(self, call_sid: str):
        """Mark knowledge retrieval start."""
        if call_sid in self.active_turns:
            turn = self.active_turns[call_sid]
            turn.knowledge_start = datetime.now(timezone.utc)
            turn.used_knowledge_base = True
    
    def mark_knowledge_end(self, call_sid: str):
        """Mark knowledge retrieval end."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].knowledge_end = datetime.now(timezone.utc)
    
    def mark_llm_start(self, call_sid: str):
        """Mark LLM processing start."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].llm_start = datetime.now(timezone.utc)
    
    def mark_llm_end(self, call_sid: str, response: str):
        """Mark LLM processing end."""
        if call_sid in self.active_turns:
            turn = self.active_turns[call_sid]
            turn.llm_end = datetime.now(timezone.utc)
            turn.agent_response = response
    
    def mark_tts_start(self, call_sid: str):
        """Mark TTS generation start."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].tts_start = datetime.now(timezone.utc)
    
    def mark_tts_end(self, call_sid: str):
        """Mark TTS generation end."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].tts_end = datetime.now(timezone.utc)
    
    def mark_audio_sent(self, call_sid: str):
        """Mark audio sent to caller."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].audio_sent = datetime.now(timezone.utc)
    
    def mark_barge_in(self, call_sid: str):
        """Mark barge-in event."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].barge_in_detected = True
    
    def mark_error(self, call_sid: str):
        """Mark error occurred."""
        if call_sid in self.active_turns:
            self.active_turns[call_sid].had_errors = True
    
    def end_turn(self, call_sid: str) -> Optional[ConversationTurn]:
        """
        Complete the current turn and store it.
        
        Args:
            call_sid: Call identifier
        
        Returns:
            Completed ConversationTurn or None
        """
        if call_sid not in self.active_turns:
            return None
        
        turn = self.active_turns.pop(call_sid)
        self.call_turns[call_sid].append(turn)
        self.total_turns += 1
        
        # Log turn metrics
        logger.info(
            f"[{call_sid}] Turn {turn.turn_number} complete: {turn.total_latency_ms:.0f}ms "
            f"(STT: {turn.stt_latency_ms:.0f}ms, LLM: {turn.llm_latency_ms:.0f}ms, "
            f"TTS: {turn.tts_latency_ms:.0f}ms)"
        )
        
        return turn
    
    def get_call_stats(self, call_sid: str) -> Dict:
        """
        Get statistics for a specific call.
        
        Args:
            call_sid: Call identifier
        
        Returns:
            Statistics dictionary
        """
        if call_sid not in self.call_turns or not self.call_turns[call_sid]:
            return {}
        
        turns = self.call_turns[call_sid]
        
        avg_total = sum(t.total_latency_ms for t in turns) / len(turns)
        avg_stt = sum(t.stt_latency_ms for t in turns) / len(turns)
        avg_llm = sum(t.llm_latency_ms for t in turns) / len(turns)
        avg_tts = sum(t.tts_latency_ms for t in turns) / len(turns)
        
        kb_turns = sum(1 for t in turns if t.used_knowledge_base)
        barge_ins = sum(1 for t in turns if t.barge_in_detected)
        
        return {
            'call_sid': call_sid,
            'total_turns': len(turns),
            'avg_total_latency_ms': avg_total,
            'avg_stt_latency_ms': avg_stt,
            'avg_llm_latency_ms': avg_llm,
            'avg_tts_latency_ms': avg_tts,
            'knowledge_base_uses': kb_turns,
            'barge_in_events': barge_ins
        }
    
    def get_global_stats(self) -> Dict:
        """Get global statistics across all calls."""
        all_turns = []
        for turns in self.call_turns.values():
            all_turns.extend(turns)
        
        if not all_turns:
            return {
                'total_turns': 0,
                'total_calls': 0
            }
        
        # Calculate percentiles
        latencies = sorted([t.total_latency_ms for t in all_turns])
        
        def percentile(data: List[float], p: int) -> float:
            """Calculate percentile."""
            if not data:
                return 0.0
            k = (len(data) - 1) * p / 100
            f = int(k)
            c = f + 1 if c < len(data) else f
            return data[f] + (k - f) * (data[c] - data[f]) if c < len(data) else data[f]
        
        return {
            'total_calls': len(self.call_turns),
            'total_turns': len(all_turns),
            'avg_latency_ms': sum(latencies) / len(latencies),
            'p50_latency_ms': percentile(latencies, 50),
            'p95_latency_ms': percentile(latencies, 95),
            'p99_latency_ms': percentile(latencies, 99),
            'min_latency_ms': min(latencies),
            'max_latency_ms': max(latencies),
            'kb_usage_rate': sum(1 for t in all_turns if t.used_knowledge_base) / len(all_turns),
            'barge_in_rate': sum(1 for t in all_turns if t.barge_in_detected) / len(all_turns)
        }


# Global instance
latency_tracker = LatencyTracker()

