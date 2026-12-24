
from groq import Groq

from app.config import settings


class GroqLLM:

    def __init__(self):
        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is missing in .env")

        self.client = Groq(
            api_key=settings.GROQ_API_KEY
        )

        self.model = settings.GROQ_MODEL

    def generate(self, messages, temperature=0.3, json_mode=False, max_tokens=None):
        """max_tokens is always sent: Groq counts it against the tokens-per-minute limit,
        so an unbounded reply can make a small request fail with a 413."""

        kwargs = {"max_completion_tokens": max_tokens or settings.LLM_MAX_TOKENS}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if "gpt-oss" in self.model:
            kwargs["reasoning_effort"] = "low"  # fewer hidden reasoning tokens = faster, cheaper

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            **kwargs,
        )

        return response.choices[0].message.content
