"""
Retry policies for external service calls.
Implements exponential backoff with jitter for resilience.
"""

import logging
import asyncio
import random
from typing import TypeVar, Callable, Optional
from functools import wraps


logger = logging.getLogger(__name__)

T = TypeVar('T')


class RetryPolicy:
    """
    Configurable retry policy with exponential backoff.
    """
    
    def __init__(
        self,
        max_attempts: int = 3,
        initial_delay: float = 0.1,
        max_delay: float = 10.0,
        exponential_base: float = 2.0,
        jitter: bool = True
    ):
        """
        Initialize retry policy.
        
        Args:
            max_attempts: Maximum retry attempts
            initial_delay: Initial delay in seconds
            max_delay: Maximum delay in seconds
            exponential_base: Exponential backoff base
            jitter: Whether to add random jitter
        """
        self.max_attempts = max_attempts
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
    
    def get_delay(self, attempt: int) -> float:
        """
        Calculate delay for retry attempt.
        
        Args:
            attempt: Attempt number (0-indexed)
        
        Returns:
            Delay in seconds
        """
        delay = min(
            self.initial_delay * (self.exponential_base ** attempt),
            self.max_delay
        )
        
        if self.jitter:
            # Add jitter (±25%)
            jitter_range = delay * 0.25
            delay += random.uniform(-jitter_range, jitter_range)
        
        return max(0, delay)
    
    async def execute(
        self,
        func: Callable,
        *args,
        retry_on_exceptions: tuple = (Exception,),
        context: str = "operation",
        **kwargs
    ) -> Optional[T]:
        """
        Execute function with retry policy.
        
        Args:
            func: Async function to execute
            *args: Function arguments
            retry_on_exceptions: Exception types to retry on
            context: Context for logging
            **kwargs: Function keyword arguments
        
        Returns:
            Function result or None if all retries failed
        """
        for attempt in range(self.max_attempts):
            try:
                result = await func(*args, **kwargs)
                
                if attempt > 0:
                    logger.info(f"{context} succeeded on attempt {attempt + 1}")
                
                return result
                
            except retry_on_exceptions as e:
                if attempt == self.max_attempts - 1:
                    # Last attempt failed
                    logger.error(
                        f"{context} failed after {self.max_attempts} attempts: {e}"
                    )
                    return None
                
                delay = self.get_delay(attempt)
                logger.warning(
                    f"{context} attempt {attempt + 1} failed: {e}. "
                    f"Retrying in {delay:.2f}s..."
                )
                
                await asyncio.sleep(delay)
            
            except Exception as e:
                # Non-retryable exception
                logger.error(f"{context} failed with non-retryable error: {e}")
                raise
        
        return None


def retry(
    max_attempts: int = 3,
    initial_delay: float = 0.1,
    retry_on: tuple = (Exception,),
    context: str = None
):
    """
    Decorator for automatic retry with exponential backoff.
    
    Args:
        max_attempts: Maximum retry attempts
        initial_delay: Initial delay in seconds
        retry_on: Exception types to retry on
        context: Context string for logging
    
    Example:
        @retry(max_attempts=3, retry_on=(ConnectionError,))
        async def fetch_data():
            ...
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            policy = RetryPolicy(
                max_attempts=max_attempts,
                initial_delay=initial_delay
            )
            
            ctx = context or func.__name__
            
            return await policy.execute(
                func,
                *args,
                retry_on_exceptions=retry_on,
                context=ctx,
                **kwargs
            )
        
        return wrapper
    return decorator


# Pre-configured retry policies
stt_retry_policy = RetryPolicy(max_attempts=3, initial_delay=0.1, max_delay=2.0)
llm_retry_policy = RetryPolicy(max_attempts=3, initial_delay=0.2, max_delay=5.0)
tts_retry_policy = RetryPolicy(max_attempts=3, initial_delay=0.1, max_delay=2.0)
livekit_retry_policy = RetryPolicy(max_attempts=5, initial_delay=0.5, max_delay=10.0)

