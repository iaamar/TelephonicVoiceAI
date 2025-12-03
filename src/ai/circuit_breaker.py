"""
Circuit breaker pattern for external service protection.
Prevents cascading failures when services are down.
"""

import logging
import asyncio
from typing import Callable, Optional, TypeVar, Dict
from datetime import datetime, timedelta, timezone
from enum import Enum
from functools import wraps


logger = logging.getLogger(__name__)

T = TypeVar('T')


class CircuitState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Service down, fail fast
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitBreaker:
    """
    Circuit breaker for protecting against failing services.
    
    States:
    - CLOSED: Normal operation, requests go through
    - OPEN: Too many failures, fail fast without calling service
    - HALF_OPEN: Testing recovery, allow limited requests
    """
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        half_open_max_calls: int = 3
    ):
        """
        Initialize circuit breaker.
        
        Args:
            name: Circuit breaker name
            failure_threshold: Consecutive failures before opening
            recovery_timeout: Seconds before attempting recovery
            half_open_max_calls: Max calls to allow in half-open state
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.half_open_calls = 0
        
        logger.info(f"CircuitBreaker '{name}' initialized")
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt recovery."""
        if self.state != CircuitState.OPEN:
            return False
        
        if self.last_failure_time is None:
            return False
        
        time_since_failure = (datetime.now(timezone.utc) - self.last_failure_time).total_seconds()
        return time_since_failure >= self.recovery_timeout
    
    def _transition_to(self, new_state: CircuitState) -> None:
        """Transition to a new state."""
        old_state = self.state
        self.state = new_state
        
        logger.info(f"CircuitBreaker '{self.name}': {old_state} → {new_state}")
        
        if new_state == CircuitState.HALF_OPEN:
            self.half_open_calls = 0
    
    def record_success(self) -> None:
        """Record a successful call."""
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            
            if self.success_count >= self.half_open_max_calls:
                # Enough successes, close the circuit
                self.failure_count = 0
                self.success_count = 0
                self._transition_to(CircuitState.CLOSED)
                logger.info(f"CircuitBreaker '{self.name}' recovered")
        
        elif self.state == CircuitState.CLOSED:
            # Reset failure count on success
            self.failure_count = 0
    
    def record_failure(self) -> None:
        """Record a failed call."""
        self.last_failure_time = datetime.now(timezone.utc)
        
        if self.state == CircuitState.HALF_OPEN:
            # Failed in half-open state, back to open
            self.success_count = 0
            self._transition_to(CircuitState.OPEN)
            logger.warning(f"CircuitBreaker '{self.name}' reopened after half-open failure")
        
        elif self.state == CircuitState.CLOSED:
            self.failure_count += 1
            
            if self.failure_count >= self.failure_threshold:
                # Too many failures, open the circuit
                self._transition_to(CircuitState.OPEN)
                logger.error(
                    f"CircuitBreaker '{self.name}' opened after "
                    f"{self.failure_count} failures"
                )
    
    def can_execute(self) -> bool:
        """
        Check if a request can be executed.
        
        Returns:
            True if request should be attempted
        """
        if self.state == CircuitState.CLOSED:
            return True
        
        if self.state == CircuitState.OPEN:
            # Check if we should attempt recovery
            if self._should_attempt_reset():
                self._transition_to(CircuitState.HALF_OPEN)
                return True
            return False
        
        if self.state == CircuitState.HALF_OPEN:
            # Allow limited calls in half-open state
            if self.half_open_calls < self.half_open_max_calls:
                self.half_open_calls += 1
                return True
            return False
        
        return False
    
    async def call(
        self,
        func: Callable,
        *args,
        fallback: Optional[Callable] = None,
        **kwargs
    ) -> Optional[T]:
        """
        Execute function through circuit breaker.
        
        Args:
            func: Async function to execute
            *args: Function arguments
            fallback: Optional fallback function if circuit is open
            **kwargs: Function keyword arguments
        
        Returns:
            Function result or fallback result
        """
        if not self.can_execute():
            logger.warning(f"CircuitBreaker '{self.name}' is OPEN, failing fast")
            
            if fallback:
                return await fallback(*args, **kwargs)
            return None
        
        try:
            result = await func(*args, **kwargs)
            self.record_success()
            return result
            
        except Exception as e:
            logger.error(f"CircuitBreaker '{self.name}' call failed: {e}")
            self.record_failure()
            
            if fallback:
                return await fallback(*args, **kwargs)
            raise
    
    def get_state(self) -> Dict:
        """
        Get current circuit breaker state.
        
        Returns:
            State dictionary
        """
        return {
            "name": self.name,
            "state": self.state,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_failure": self.last_failure_time.isoformat() if self.last_failure_time else None
        }


def circuit_breaker(
    name: str,
    failure_threshold: int = 5,
    recovery_timeout: int = 60
):
    """
    Decorator for circuit breaker pattern.
    
    Args:
        name: Circuit breaker name
        failure_threshold: Failures before opening
        recovery_timeout: Seconds before recovery attempt
    
    Example:
        @circuit_breaker("deepgram_stt", failure_threshold=3)
        async def call_deepgram_api():
            ...
    """
    breaker = CircuitBreaker(name, failure_threshold, recovery_timeout)
    
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await breaker.call(func, *args, **kwargs)
        
        # Attach breaker to function for monitoring
        wrapper.circuit_breaker = breaker
        return wrapper
    
    return decorator


# Pre-configured circuit breakers for each service
stt_circuit_breaker = CircuitBreaker("deepgram_stt", failure_threshold=5, recovery_timeout=60)
llm_circuit_breaker = CircuitBreaker("openai_llm", failure_threshold=5, recovery_timeout=30)
tts_circuit_breaker = CircuitBreaker("elevenlabs_tts", failure_threshold=5, recovery_timeout=60)
livekit_circuit_breaker = CircuitBreaker("livekit", failure_threshold=3, recovery_timeout=120)

