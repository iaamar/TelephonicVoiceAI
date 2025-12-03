"""
Twilio webhook handler for incoming calls and call events.
"""

import logging
from typing import Dict
from twilio.twiml.voice_response import VoiceResponse, Connect, Stream
from twilio.request_validator import RequestValidator

from ..config import settings


logger = logging.getLogger(__name__)


class TwilioHandler:
    """
    Handles Twilio webhook requests and generates TwiML responses.
    """
    
    def __init__(self):
        self.validator = RequestValidator(settings.twilio_auth_token)
    
    def validate_request(
        self,
        url: str,
        params: Dict,
        signature: str
    ) -> bool:
        """
        Validate that the request actually came from Twilio.
        
        Args:
            url: The full URL of the webhook
            params: POST parameters from the request
            signature: X-Twilio-Signature header value
        
        Returns:
            True if valid, False otherwise
        """
        return self.validator.validate(url, params, signature)
    
    def generate_connect_twiml(
        self,
        call_sid: str,
        websocket_url: str
    ) -> str:
        """
        Generate TwiML to connect the call to a WebSocket stream.
        
        This establishes a bidirectional audio stream between Twilio
        and our media server (LiveKit).
        
        Args:
            call_sid: Twilio call SID
            websocket_url: WebSocket URL to stream audio to/from
        
        Returns:
            TwiML XML string
        """
        response = VoiceResponse()
        
        # Optional: Play a greeting while connecting
        response.say(
            "Please wait while we connect you to an agent.",
            voice="Polly.Joanna",
            language="en-US"
        )
        
        # Connect to WebSocket for bidirectional audio streaming
        connect = Connect()
        stream = Stream(url=websocket_url)
        
        # Pass call metadata to the WebSocket
        stream.parameter(name="call_sid", value=call_sid)
        
        connect.append(stream)
        response.append(connect)
        
        logger.info(f"Generated TwiML for call {call_sid}")
        return str(response)
    
    def generate_simple_twiml(self, message: str) -> str:
        """
        Generate simple TwiML with a text-to-speech message.
        Useful for error handling or testing.
        
        Args:
            message: Message to speak to the caller
        
        Returns:
            TwiML XML string
        """
        response = VoiceResponse()
        response.say(message, voice="Polly.Joanna", language="en-US")
        response.hangup()
        return str(response)
    
    def generate_hangup_twiml(self) -> str:
        """Generate TwiML to immediately hangup the call."""
        response = VoiceResponse()
        response.hangup()
        return str(response)
    
    @staticmethod
    def extract_call_info(form_data: Dict) -> Dict:
        """
        Extract relevant call information from Twilio webhook payload.
        
        Args:
            form_data: POST form data from Twilio webhook
        
        Returns:
            Dictionary with extracted call information
        """
        return {
            "call_sid": form_data.get("CallSid"),
            "from": form_data.get("From"),
            "to": form_data.get("To"),
            "call_status": form_data.get("CallStatus"),
            "direction": form_data.get("Direction"),
            "from_city": form_data.get("FromCity"),
            "from_state": form_data.get("FromState"),
            "from_country": form_data.get("FromCountry"),
            "caller_name": form_data.get("CallerName"),
        }


