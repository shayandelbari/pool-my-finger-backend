"""Talking to a model: the interface the worker uses, Gemini behind it, and a fake.

The Gemini client calls the REST API directly with httpx instead of using Google's SDK:
it's one endpoint, it keeps the dependency list short, and every path (rate limits,
blocked answers, bad keys) can be tested with a fake transport.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


@dataclass(frozen=True)
class LlmResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LlmError(Exception):
    pass


class RateLimited(LlmError):
    """The model refused for quota reasons. The job is fine; the model needs a rest."""

    def __init__(self, message: str, *, daily: bool = False, retry_after: float | None = None):
        super().__init__(message)
        self.daily = daily  # the day's quota is gone, not just this minute's
        self.retry_after = retry_after  # seconds, when the API said


class TemporaryError(LlmError):
    """Worth trying again later: timeouts, 5xx."""


class PermanentError(LlmError):
    """This job will never work as it is: bad request, blocked answer."""


class Misconfigured(LlmError):
    """Our setup is wrong (API key, model name). No job should pay for that."""


class LlmClient(Protocol):
    def generate(self, *, model: str, prompt: str) -> LlmResponse: ...


class FakeClient:
    """Answers from a script. Each item is a text, an LlmResponse or an exception to raise."""

    def __init__(self, *answers: str | LlmResponse | Exception) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, str]] = []  # (model, prompt)

    def generate(self, *, model: str, prompt: str) -> LlmResponse:
        self.calls.append((model, prompt))
        if not self.answers:
            raise AssertionError("FakeClient was called more often than it has answers")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, LlmResponse) else LlmResponse(text=answer)


class GeminiClient:
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=self.BASE_URL,
            headers={"x-goog-api-key": api_key},  # in a header, so it never lands in a URL log
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def generate(self, *, model: str, prompt: str) -> LlmResponse:
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            # JSON only, and as repeatable as the model allows. The schema itself is in
            # the prompt and enforced by the worker, which works on every model version.
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        try:
            response = self._http.post(f"/models/{model}:generateContent", json=body)
        except httpx.TransportError as error:
            raise TemporaryError(f"network: {type(error).__name__}") from error
        if response.status_code != 200:
            raise _error_for(response)
        return _read_answer(response.json())


def _read_answer(data: dict[str, Any]) -> LlmResponse:
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates")
        raise PermanentError(f"the model returned no answer ({reason})")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    if not text.strip():
        reason = candidates[0].get("finishReason", "unknown")
        raise TemporaryError(f"the model returned an empty answer (finishReason: {reason})")
    usage = data.get("usageMetadata") or {}
    return LlmResponse(
        text=text,
        input_tokens=usage.get("promptTokenCount", 0),
        # Thinking tokens are billed as output.
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    )


def _error_for(response: httpx.Response) -> LlmError:
    status = response.status_code
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    message = f"HTTP {status}: {str(error.get('message', ''))[:300]}".rstrip(": ")
    if status == 429:
        details = str(error.get("details", ""))
        return RateLimited(
            message,
            # Google names the exhausted quota, e.g. "GenerateRequestsPerDayPerProjectPerModel".
            daily="PerDay" in details or "per day" in message.lower(),
            retry_after=_retry_after(response, details),
        )
    if status in (401, 403, 404):  # bad key, key without access, unknown model
        return Misconfigured(message)
    if status >= 500 or status == 408:
        return TemporaryError(message)
    return PermanentError(message)


def _retry_after(response: httpx.Response, details: str) -> float | None:
    header = response.headers.get("Retry-After", "")
    if header.isdigit():
        return float(header)
    match = re.search(r"retryDelay'?\"?:\s*'?\"?(\d+(?:\.\d+)?)s", details)  # RetryInfo: "37s"
    return float(match[1]) if match else None


ClientFactory = Callable[[str], LlmClient | None]
