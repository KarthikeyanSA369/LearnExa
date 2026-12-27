import os
import time
from threading import Lock
from typing import Iterator, List, Optional

from dotenv import load_dotenv
from groq import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    Groq,
    RateLimitError,
)

from core.logger import get_logger

load_dotenv(override=True)
logger = get_logger("learnexa.llm_engine")

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
MAX_RETRIES = 2


class ModelUnavailableError(Exception):
    pass


class GroqLLMEngine:
    def __init__(self) -> None:
        self._client: Optional[Groq] = None
        self._lock = Lock()

    def get_model_name(self) -> str:
        return os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL

    def _get_client(self) -> Groq:
        api_key = os.getenv("GROQ_API_KEY", "").strip()
        if not api_key:
            raise ModelUnavailableError(
                "GROQ_API_KEY is not configured. Set GROQ_API_KEY in .env or Hugging Face Space Secrets."
            )
        if self._client is None:
            with self._lock:
                if self._client is None:
                    self._client = Groq(
                        api_key=api_key,
                        timeout=45.0,
                        max_retries=0,
                    )
                    logger.info("Initialized Groq client (model=%s)", self.get_model_name())
        return self._client

    def _retry_delay(self, exc: Exception, attempt: int) -> float:
        resp = getattr(exc, "response", None)
        if resp is not None:
            retry_after = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
            if retry_after:
                try:
                    return min(float(retry_after), 10.0)
                except ValueError:
                    pass
        return min(1.5 * (attempt + 1), 6.0)

    def _map_groq_error(self, exc: Exception) -> ModelUnavailableError:
        if isinstance(exc, AuthenticationError):
            return ModelUnavailableError(
                "Groq authentication failed. Please verify GROQ_API_KEY."
            )
        if isinstance(exc, RateLimitError):
            return ModelUnavailableError(
                "Groq rate limit exceeded (HTTP 429). Please wait a moment and try again."
            )
        if isinstance(exc, APITimeoutError):
            return ModelUnavailableError(
                "Groq API request timed out. Please try again."
            )
        if isinstance(exc, APIConnectionError):
            return ModelUnavailableError(
                "Network error connecting to Groq API. Check your internet connection."
            )
        if isinstance(exc, BadRequestError):
            msg = str(exc)
            if "context" in msg.lower() or "token" in msg.lower():
                return ModelUnavailableError(
                    "The prompt exceeded the model's context length. Try a shorter question."
                )
            return ModelUnavailableError(
                f"Invalid Groq request or model ({self.get_model_name()}): {msg}"
            )
        if isinstance(exc, APIError):
            return ModelUnavailableError(f"Groq API service error: {exc}")
        return ModelUnavailableError(f"Groq inference failed: {exc}")

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.35,
        top_p: float = 0.9,
    ) -> str:
        client = self._get_client()
        model = self.get_model_name()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        last_exc: Optional[Exception] = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                resp = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_tokens=max_tokens or int(os.getenv("GROQ_MAX_TOKENS", "768")),
                    temperature=temperature,
                    top_p=top_p,
                )
                content = (resp.choices[0].message.content or "").strip()
                if not content:
                    raise ModelUnavailableError("Groq returned an empty response.")
                return content
            except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
                last_exc = exc
                if attempt < MAX_RETRIES:
                    delay = self._retry_delay(exc, attempt)
                    logger.warning("Transient Groq error (%s), retrying in %.1fs", type(exc).__name__, delay)
                    time.sleep(delay)
                    continue
                raise self._map_groq_error(exc) from exc
            except (AuthenticationError, BadRequestError, APIError) as exc:
                raise self._map_groq_error(exc) from exc

        raise self._map_groq_error(last_exc or RuntimeError("Unknown Groq error"))

    def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.35,
        top_p: float = 0.9,
    ) -> Iterator[str]:
        client = self._get_client()
        model = self.get_model_name()
        messages: List[dict] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        for attempt in range(MAX_RETRIES + 1):
            try:
                completion = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_tokens=max_tokens or int(os.getenv("GROQ_MAX_TOKENS", "768")),
                    temperature=temperature,
                    top_p=top_p,
                    stream=True,
                )
                partial = ""
                for chunk in completion:
                    delta = chunk.choices[0].delta.content if chunk.choices else None
                    if delta:
                        partial += delta
                        yield partial
                if not partial.strip():
                    raise ModelUnavailableError("Groq stream returned an empty response.")
                return
            except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
                if attempt < MAX_RETRIES:
                    delay = self._retry_delay(exc, attempt)
                    logger.warning("Transient Groq stream error (%s), retrying in %.1fs", type(exc).__name__, delay)
                    time.sleep(delay)
                    continue
                raise self._map_groq_error(exc) from exc
            except (AuthenticationError, BadRequestError, APIError) as exc:
                raise self._map_groq_error(exc) from exc


llm_engine = GroqLLMEngine()
