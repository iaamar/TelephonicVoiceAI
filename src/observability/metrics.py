"""
Prometheus metrics for monitoring system performance.
Tracks calls, latency, errors, and quality metrics.
"""

import logging
from prometheus_client import Counter, Gauge, Histogram, Summary
from enum import Enum


logger = logging.getLogger(__name__)


# ============================================================================
# Call Metrics
# ============================================================================

# Total calls handled
calls_total = Counter(
    'cozmoai_calls_total',
    'Total number of calls handled',
    ['status']  # status: completed, failed, rejected
)

# Active calls
calls_active = Gauge(
    'cozmoai_calls_active',
    'Number of currently active calls'
)

# Active sessions (with agent)
sessions_active = Gauge(
    'cozmoai_sessions_active',
    'Number of active call sessions with agent'
)

# Call duration
call_duration_seconds = Histogram(
    'cozmoai_call_duration_seconds',
    'Call duration in seconds',
    buckets=[10, 30, 60, 120, 300, 600, 1800]  # 10s to 30min
)

# ============================================================================
# Latency Metrics
# ============================================================================

# End-to-end latency (caller speech → response)
latency_end_to_end = Histogram(
    'cozmoai_latency_end_to_end_ms',
    'End-to-end latency from caller speech to response (milliseconds)',
    buckets=[100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1500, 2000]
)

# STT latency
latency_stt = Histogram(
    'cozmoai_latency_stt_ms',
    'Speech-to-text latency (milliseconds)',
    buckets=[50, 100, 150, 200, 250, 300, 400, 500]
)

# Knowledge retrieval latency
latency_knowledge = Histogram(
    'cozmoai_latency_knowledge_ms',
    'Knowledge base retrieval latency (milliseconds)',
    buckets=[10, 25, 50, 75, 100, 150, 200]
)

# LLM latency
latency_llm = Histogram(
    'cozmoai_latency_llm_ms',
    'LLM response latency (milliseconds)',
    buckets=[100, 200, 300, 400, 500, 750, 1000, 1500]
)

# TTS latency
latency_tts = Histogram(
    'cozmoai_latency_tts_ms',
    'Text-to-speech latency (milliseconds)',
    buckets=[50, 100, 150, 200, 250, 300, 400, 500]
)

# ============================================================================
# Error Metrics
# ============================================================================

# Errors by component
errors_total = Counter(
    'cozmoai_errors_total',
    'Total errors by component',
    ['component', 'error_type']
)

# Failed call setups
call_setup_failures = Counter(
    'cozmoai_call_setup_failures_total',
    'Failed call setup attempts',
    ['reason']
)

# ============================================================================
# Agent Metrics
# ============================================================================

# Conversation turns
conversation_turns = Counter(
    'cozmoai_conversation_turns_total',
    'Total conversation turns (user speech + agent response)'
)

# Agent state changes
agent_state_changes = Counter(
    'cozmoai_agent_state_changes_total',
    'Agent state transitions',
    ['from_state', 'to_state']
)

# Barge-in events
barge_in_events = Counter(
    'cozmoai_barge_in_events_total',
    'Number of barge-in events (user interrupting agent)'
)

# ============================================================================
# Knowledge Base Metrics
# ============================================================================

# Knowledge base queries
kb_queries_total = Counter(
    'cozmoai_kb_queries_total',
    'Total knowledge base queries',
    ['category']
)

# Knowledge base hits (relevant results found)
kb_hits = Counter(
    'cozmoai_kb_hits_total',
    'Knowledge base queries that found relevant results',
    ['category']
)

# Knowledge base documents
kb_documents_total = Gauge(
    'cozmoai_kb_documents_total',
    'Total documents in knowledge base'
)

# ============================================================================
# Audio Quality Metrics (Placeholder for Phase 6)
# ============================================================================

# Audio processing
audio_chunks_processed = Counter(
    'cozmoai_audio_chunks_processed_total',
    'Total audio chunks processed',
    ['direction']  # inbound, outbound
)

# Audio bytes
audio_bytes_processed = Counter(
    'cozmoai_audio_bytes_processed_total',
    'Total audio bytes processed',
    ['direction']
)

# ============================================================================
# Resource Metrics
# ============================================================================

# LiveKit rooms
livekit_rooms_active = Gauge(
    'cozmoai_livekit_rooms_active',
    'Number of active LiveKit rooms'
)

# WebSocket connections
websocket_connections_active = Gauge(
    'cozmoai_websocket_connections_active',
    'Number of active WebSocket connections'
)


# ============================================================================
# Helper Functions
# ============================================================================

class MetricsRecorder:
    """
    Helper class to record metrics throughout the application.
    """
    
    @staticmethod
    def record_call_started():
        """Record a new call started."""
        calls_active.inc()
        calls_total.labels(status='started').inc()
    
    @staticmethod
    def record_call_ended(duration_seconds: float, status: str = 'completed'):
        """
        Record a call ended.
        
        Args:
            duration_seconds: Call duration
            status: Call status (completed, failed)
        """
        calls_active.dec()
        calls_total.labels(status=status).inc()
        call_duration_seconds.observe(duration_seconds)
    
    @staticmethod
    def record_session_started():
        """Record a new session started."""
        sessions_active.inc()
    
    @staticmethod
    def record_session_ended():
        """Record a session ended."""
        sessions_active.dec()
    
    @staticmethod
    def record_latency(
        stt_ms: float,
        llm_ms: float,
        tts_ms: float,
        knowledge_ms: float = 0.0
    ):
        """
        Record latency metrics for a conversation turn.
        
        Args:
            stt_ms: STT latency
            llm_ms: LLM latency
            tts_ms: TTS latency
            knowledge_ms: Knowledge retrieval latency
        """
        latency_stt.observe(stt_ms)
        latency_llm.observe(llm_ms)
        latency_tts.observe(tts_ms)
        
        if knowledge_ms > 0:
            latency_knowledge.observe(knowledge_ms)
        
        # Total end-to-end
        total = stt_ms + llm_ms + tts_ms + knowledge_ms
        latency_end_to_end.observe(total)
        
        conversation_turns.inc()
    
    @staticmethod
    def record_error(component: str, error_type: str):
        """
        Record an error.
        
        Args:
            component: Component name (stt, llm, tts, livekit, etc.)
            error_type: Error type/class name
        """
        errors_total.labels(component=component, error_type=error_type).inc()
    
    @staticmethod
    def record_call_setup_failure(reason: str):
        """
        Record a failed call setup.
        
        Args:
            reason: Failure reason
        """
        call_setup_failures.labels(reason=reason).inc()
    
    @staticmethod
    def record_state_change(from_state: str, to_state: str):
        """
        Record agent state transition.
        
        Args:
            from_state: Previous state
            to_state: New state
        """
        agent_state_changes.labels(from_state=from_state, to_state=to_state).inc()
    
    @staticmethod
    def record_barge_in():
        """Record a barge-in event."""
        barge_in_events.inc()
    
    @staticmethod
    def record_kb_query(category: str, found_results: bool):
        """
        Record a knowledge base query.
        
        Args:
            category: Query category
            found_results: Whether results were found
        """
        kb_queries_total.labels(category=category).inc()
        if found_results:
            kb_hits.labels(category=category).inc()
    
    @staticmethod
    def update_kb_document_count(count: int):
        """
        Update knowledge base document count.
        
        Args:
            count: Total documents
        """
        kb_documents_total.set(count)
    
    @staticmethod
    def record_audio_chunk(direction: str, byte_count: int):
        """
        Record audio processing.
        
        Args:
            direction: 'inbound' or 'outbound'
            byte_count: Number of bytes processed
        """
        audio_chunks_processed.labels(direction=direction).inc()
        audio_bytes_processed.labels(direction=direction).inc(byte_count)
    
    @staticmethod
    def update_livekit_rooms(count: int):
        """
        Update active LiveKit room count.
        
        Args:
            count: Number of active rooms
        """
        livekit_rooms_active.set(count)
    
    @staticmethod
    def update_websocket_connections(count: int):
        """
        Update active WebSocket connection count.
        
        Args:
            count: Number of active connections
        """
        websocket_connections_active.set(count)


# Global instance
metrics_recorder = MetricsRecorder()

