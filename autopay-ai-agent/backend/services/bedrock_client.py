import boto3
import json
import logging
import re
import botocore.exceptions

from backend.config import Config

logger = logging.getLogger(__name__)


class BedrockClient:
    def __init__(self):
        self.model_id = Config.BEDROCK_MODEL_ID
        self.fallback_model_id = Config.BEDROCK_FALLBACK_MODEL_ID
        self.force_mock = Config.USE_MOCK_BEDROCK
        self.client = None

        if self.force_mock:
            logger.info("Bedrock mock mode enabled via USE_MOCK_BEDROCK=true.")
            return

        try:
            self.client = boto3.client("bedrock-runtime", region_name=Config.AWS_REGION)
        except Exception as e:
            logger.warning("Failed to initialize Bedrock client: %s", e)

    def invoke(self, system_prompt: str, user_message: str, max_tokens: int = 1024) -> str:
        if self.client is None:
            raise RuntimeError("Bedrock client not initialized")

        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_message}]
        }

        try:
            response = self.client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body)
            )
            response_body = json.loads(response.get("body").read().decode('utf-8'))
            return response_body["content"][0]["text"]
        except botocore.exceptions.ClientError as e:
            # Optional fallback model for resiliency during demos.
            if self.fallback_model_id:
                logger.warning("Primary Bedrock model failed, trying fallback model. Error: %s", e)
                response = self.client.invoke_model(
                    modelId=self.fallback_model_id,
                    body=json.dumps(
                        {
                            "inputText": f"System: {system_prompt}\n\nUser: {user_message}",
                            "textGenerationConfig": {
                                "maxTokenCount": max_tokens,
                                "temperature": 0.2,
                            },
                        }
                    ),
                )
                response_body = json.loads(response.get("body").read().decode("utf-8"))
                return response_body.get("results", [{}])[0].get("outputText", "")
            raise RuntimeError(f"Bedrock API error: {str(e)}")

    def invoke_json(self, system_prompt: str, user_message: str, max_tokens: int = 1024) -> dict:
        raw_text = self.invoke(system_prompt, user_message, max_tokens)

        # Strip markdown fences if present.
        cleaned_text = raw_text.strip()
        if cleaned_text.startswith("```json"):
            cleaned_text = cleaned_text[len("```json"):]
        elif cleaned_text.startswith("```"):
            cleaned_text = cleaned_text[len("```"):]

        if cleaned_text.endswith("```"):
            cleaned_text = cleaned_text[:-len("```")]

        cleaned_text = cleaned_text.strip()

        try:
            return json.loads(cleaned_text)
        except json.JSONDecodeError:
            # Last-resort extraction when model returns extra prose around JSON.
            json_match = re.search(r"\{[\s\S]*\}", cleaned_text)
            if json_match:
                return json.loads(json_match.group(0))
            raise ValueError(f"Model returned invalid JSON: {raw_text}")

    def is_available(self) -> bool:
        return self.client is not None and not self.force_mock

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    client = BedrockClient()
    print(f"Bedrock Client Available: {client.is_available()}")
