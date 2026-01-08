import os
import json
from typing import Any, Dict, Optional
from dotenv import load_dotenv
from groq import Groq


class GroqJSONParseError(ValueError):
    def __init__(self, message: str, *, raw_text: str, model: str):
        super().__init__(message)
        self.raw_text = raw_text
        self.model = model

class GroqManager:
    def __init__(self, api_key: Optional[str] = None, default_model: str = "meta-llama/llama-4-maverick-17b-128e-instruct"):
        load_dotenv()
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.default_model = default_model
        self.client = Groq(api_key=self.api_key) if self.api_key else None

    def _require_client(self) -> Groq:
        if self.client is None:
            raise RuntimeError("GROQ_API_KEY not found in environment variables")
        return self.client

    def chat_json(
        self,
        *,
        system: str,
        user: str,
        model: Optional[str] = None,
        temperature: float = 0,
        max_repair_attempts: int = 2,
    ) -> Dict[str, Any]:
        client = self._require_client()
        chosen_model = model or self.default_model

        original_user = user

        last_text = ""
        for attempt in range(max_repair_attempts + 1):
            if attempt == 0:
                user_msg = original_user
            else:
                user_msg = (
                    original_user
                    + "\n\nThe previous response was not valid JSON. Return ONLY valid JSON (no markdown, no extra text)."
                )

            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": user_msg},
            ]

            try:
                kwargs = {
                    "model": chosen_model,
                    "temperature": temperature,
                    "messages": messages,
                }
                kwargs["response_format"] = {"type": "json_object"}

                resp = client.chat.completions.create(**kwargs)
                text = (resp.choices[0].message.content or "").strip()
                last_text = text
                return json.loads(text)
            except Exception as e:
                if not last_text:
                    last_text = f"[EXCEPTION] {type(e).__name__}: {str(e)}"
                continue

        raise GroqJSONParseError(
            "Failed to parse JSON from Groq response",
            raw_text=last_text,
            model=chosen_model,
        )

    def chat_text(
        self,
        *,
        system: str,
        user: str,
        model: Optional[str] = None,
        temperature: float = 0,
    ) -> str:
        client = self._require_client()
        chosen_model = model or self.default_model
        resp = client.chat.completions.create(
            model=chosen_model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return (resp.choices[0].message.content or "").strip()

