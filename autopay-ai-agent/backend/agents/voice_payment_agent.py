import re

from backend.services.bedrock_client import BedrockClient


class VoicePaymentAgent:
    def __init__(self, bedrock_client: BedrockClient):
        self.bedrock_client = bedrock_client

    def normalize_transcript(self, transcript: str) -> str:
        text = " ".join(transcript.split())
        # Basic cleanup for common ASR artifacts.
        text = re.sub(r"\brupees\b", "INR", text, flags=re.IGNORECASE)
        text = re.sub(r"\brs\b", "INR", text, flags=re.IGNORECASE)
        return text.strip()

    def verify_voice_intent(
        self,
        transcript: str,
        require_confirmation_phrase: bool,
        confirmation_phrase: str,
    ) -> bool:
        if not require_confirmation_phrase:
            return True

        normalized = transcript.lower()
        phrase = (confirmation_phrase or "").strip().lower()
        if phrase and phrase in normalized:
            return True

        # Optional LLM fallback for fuzzy confirmation detection.
        if self.bedrock_client.is_available():
            prompt = (
                "Respond with only YES or NO. "
                "Does this transcript clearly confirm user consent to execute payment?"
            )
            try:
                answer = self.bedrock_client.invoke(prompt, transcript, max_tokens=20).strip().upper()
                return answer.startswith("YES")
            except Exception:
                pass
        return False
