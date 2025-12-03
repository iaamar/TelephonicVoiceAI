"""
LLM client using OpenAI GPT-4.
Handles conversational AI logic with streaming support.
"""

import logging
import asyncio
from typing import Optional, List, Dict, AsyncIterator
from openai import AsyncOpenAI

from ..config import settings


logger = logging.getLogger(__name__)


class LLMClient:
    """
    OpenAI GPT-4 client for conversational AI.
    Supports streaming responses for lower perceived latency.
    """
    
    def __init__(self, system_prompt: Optional[str] = None):
        """
        Initialize OpenAI client.
        
        Args:
            system_prompt: Default system prompt for the AI agent
        """
        self.api_key = settings.openai_api_key
        
        if not self.api_key:
            logger.warning("OpenAI API key not configured")
            self.client = None
        else:
            self.client = AsyncOpenAI(api_key=self.api_key)
            logger.info("OpenAI LLM client initialized")
        
        self.default_system_prompt = system_prompt or self._get_default_system_prompt()
        self.conversation_history: Dict[str, List[Dict]] = {}
    
    def _get_default_system_prompt(self) -> str:
        """Get default system prompt for the AI agent."""
        return """You are Cozmo, a friendly AI assistant on a phone call.

CRITICAL: Be ULTRA brief. Max 1 SHORT sentence per response.
- Answer in 5-10 words when possible
- No explanations unless asked
- No greetings mid-conversation
- Speed over completeness"""
    
    async def get_completion(
        self,
        user_message: str,
        call_sid: str,
        model: str = "gpt-3.5-turbo-1106",  # Fastest stable model
        temperature: float = 0.6,  # Lower for consistency
        max_tokens: int = 60,  # Shorter = faster (was 80)
    ) -> Optional[str]:
        """
        Get completion from LLM (non-streaming).
        
        Args:
            user_message: User's input text
            call_sid: Call identifier for conversation context
            model: OpenAI model to use
            temperature: Response randomness (0-1)
            max_tokens: Maximum response length
        
        Returns:
            AI response text or None
        """
        if not self.client:
            logger.error("OpenAI client not initialized")
            return None
        
        try:
            # Get or create conversation history
            if call_sid not in self.conversation_history:
                self.conversation_history[call_sid] = [
                    {"role": "system", "content": self.default_system_prompt}
                ]
            
            # Trim history before adding new message
            self.trim_conversation_history(call_sid, max_messages=10)
            
            # Add user message
            self.conversation_history[call_sid].append({
                "role": "user",
                "content": user_message
            })
            
            # Get completion
            response = await self.client.chat.completions.create(
                model=model,
                messages=self.conversation_history[call_sid],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            
            assistant_message = response.choices[0].message.content
            
            # Add assistant response to history
            self.conversation_history[call_sid].append({
                "role": "assistant",
                "content": assistant_message
            })
            
            logger.info(
                f"[{call_sid}] LLM: '{user_message}' → '{assistant_message}'"
            )
            
            return assistant_message
            
        except Exception as e:
            logger.error(f"LLM completion error: {e}", exc_info=True)
            return None
    
    async def get_completion_streaming(
        self,
        user_message: str,
        call_sid: str,
        model: str = "gpt-3.5-turbo-1106",  # Fastest stable model
        temperature: float = 0.6,  # Lower for consistency  
        max_tokens: int = 60,  # Shorter responses = faster (was 80)
    ) -> AsyncIterator[str]:
        """
        Get streaming completion from LLM.
        Yields response tokens as they're generated.
        
        Args:
            user_message: User's input text
            call_sid: Call identifier
            model: OpenAI model to use
            temperature: Response randomness
            max_tokens: Maximum response length
        
        Yields:
            Response text chunks
        """
        if not self.client:
            logger.error("OpenAI client not initialized")
            return
        
        try:
            # Get or create conversation history
            if call_sid not in self.conversation_history:
                self.conversation_history[call_sid] = [
                    {"role": "system", "content": self.default_system_prompt}
                ]
            
            # Trim history before adding new message
            self.trim_conversation_history(call_sid, max_messages=10)
            
            # Add user message
            self.conversation_history[call_sid].append({
                "role": "user",
                "content": user_message
            })
            
            # Stream completion
            full_response = ""
            
            stream = await self.client.chat.completions.create(
                model=model,
                messages=self.conversation_history[call_sid],
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full_response += content
                    yield content
            
            # Add complete response to history
            self.conversation_history[call_sid].append({
                "role": "assistant",
                "content": full_response
            })
            
            logger.info(f"[{call_sid}] LLM streaming: '{user_message}' → '{full_response[:50]}...'")
            
        except Exception as e:
            logger.error(f"LLM streaming error: {e}", exc_info=True)
    
    def add_system_message(self, call_sid: str, message: str) -> None:
        """
        Add a system message to conversation history.
        Useful for injecting context or instructions mid-conversation.
        
        Args:
            call_sid: Call identifier
            message: System message content
        """
        if call_sid not in self.conversation_history:
            self.conversation_history[call_sid] = [
                {"role": "system", "content": self.default_system_prompt}
            ]
        
        self.conversation_history[call_sid].append({
            "role": "system",
            "content": message
        })
    
    def get_conversation_history(self, call_sid: str) -> List[Dict]:
        """
        Get conversation history for a call.
        
        Args:
            call_sid: Call identifier
        
        Returns:
            List of message dicts
        """
        return self.conversation_history.get(call_sid, [])
    
    def clear_conversation_history(self, call_sid: str) -> None:
        """
        Clear conversation history for a call.
        
        Args:
            call_sid: Call identifier
        """
        if call_sid in self.conversation_history:
            del self.conversation_history[call_sid]
            logger.info(f"Cleared conversation history for {call_sid}")
    
    def trim_conversation_history(
        self,
        call_sid: str,
        max_messages: int = 20
    ) -> None:
        """
        Trim conversation history to prevent token limit issues.
        Keeps system prompt and most recent messages.
        
        Args:
            call_sid: Call identifier
            max_messages: Maximum number of messages to keep
        """
        if call_sid not in self.conversation_history:
            return
        
        history = self.conversation_history[call_sid]
        
        if len(history) > max_messages:
            # Keep system prompt (first message) and most recent messages
            self.conversation_history[call_sid] = [
                history[0]
            ] + history[-(max_messages - 1):]
            
            logger.info(f"Trimmed conversation history for {call_sid}")
    
    def get_token_count_estimate(self, call_sid: str) -> int:
        """
        Estimate token count for conversation history.
        Rough estimate: 1 token ≈ 4 characters.
        
        Args:
            call_sid: Call identifier
        
        Returns:
            Estimated token count
        """
        if call_sid not in self.conversation_history:
            return 0
        
        total_chars = sum(
            len(msg["content"])
            for msg in self.conversation_history[call_sid]
        )
        
        return total_chars // 4
    
    async def generate_greeting(self, call_sid: str, caller_info: Optional[Dict] = None) -> str:
        """
        Generate a personalized greeting for the caller.
        
        Args:
            call_sid: Call identifier
            caller_info: Optional caller information (name, phone, etc.)
        
        Returns:
            Greeting text
        """
        context = "Generate a brief, friendly greeting for a phone call."
        
        if caller_info:
            context += f" The caller's information: {caller_info}"
        
        response = await self.get_completion(
            context,
            call_sid,
            max_tokens=50,
            temperature=0.8
        )
        
        return response or "Hello! I'm Cozmo, your AI assistant. How can I help you today?"


