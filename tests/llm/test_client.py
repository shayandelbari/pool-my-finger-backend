import httpx
import pytest

from app.llm.client import (
    FakeClient,
    GeminiClient,
    LlmResponse,
    Misconfigured,
    PermanentError,
    RateLimited,
    TemporaryError,
)


def gemini(handler) -> GeminiClient:
    return GeminiClient("secret-key", transport=httpx.MockTransport(handler))


def answer(text: str = '{"ok": true}', **extra) -> dict:
    return {
        "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 30},
        **extra,
    }


def test_gemini_request_and_answer():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answer())

    response = gemini(handler).generate(model="gemini-test", prompt="Read this page")

    (request,) = seen
    assert request.url.path == "/v1beta/models/gemini-test:generateContent"
    assert request.headers["x-goog-api-key"] == "secret-key"
    assert "secret-key" not in str(request.url)
    body = request.read().decode()
    assert '"text":"Read this page"' in body and '"responseMimeType":"application/json"' in body
    assert (response.text, response.input_tokens, response.output_tokens) == (
        '{"ok": true}',
        120,
        30,
    )


def test_thinking_parts_are_left_out_of_the_text_but_counted_as_output():
    data = answer()
    data["candidates"][0]["content"]["parts"].insert(0, {"text": "hmm", "thought": True})
    data["usageMetadata"]["thoughtsTokenCount"] = 50

    response = gemini(lambda request: httpx.Response(200, json=data)).generate(
        model="m", prompt="p"
    )

    assert response.text == '{"ok": true}'
    assert response.output_tokens == 80


def rate_limit(quota_id: str) -> httpx.Response:
    details = [
        {
            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
            "violations": [{"quotaId": quota_id}],
        },
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"},
    ]
    return httpx.Response(429, json={"error": {"message": "Quota exceeded", "details": details}})


def test_per_minute_rate_limit_carries_the_wait():
    client = gemini(
        lambda request: rate_limit("GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
    )

    with pytest.raises(RateLimited) as caught:
        client.generate(model="m", prompt="p")

    assert caught.value.daily is False
    assert caught.value.retry_after == 37.0


def test_daily_quota_is_recognised():
    client = gemini(lambda request: rate_limit("GenerateRequestsPerDayPerProjectPerModel-FreeTier"))

    with pytest.raises(RateLimited) as caught:
        client.generate(model="m", prompt="p")

    assert caught.value.daily is True


@pytest.mark.parametrize(
    ("status", "error"),
    [(400, PermanentError), (401, Misconfigured), (403, Misconfigured), (404, Misconfigured),
     (500, TemporaryError), (503, TemporaryError)],
)  # fmt: skip
def test_http_errors_are_sorted_by_what_to_do_about_them(status: int, error: type):
    client = gemini(lambda request: httpx.Response(status, json={"error": {"message": "nope"}}))

    with pytest.raises(error, match=f"HTTP {status}: nope"):
        client.generate(model="m", prompt="p")


def test_timeouts_are_temporary_and_blocked_answers_are_permanent():
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    blocked = {"promptFeedback": {"blockReason": "SAFETY"}}

    with pytest.raises(TemporaryError, match="ReadTimeout"):
        gemini(timeout).generate(model="m", prompt="p")
    with pytest.raises(PermanentError, match="SAFETY"):
        gemini(lambda request: httpx.Response(200, json=blocked)).generate(model="m", prompt="p")
    with pytest.raises(TemporaryError, match="empty answer"):
        gemini(lambda request: httpx.Response(200, json=answer(text=" "))).generate(
            model="m", prompt="p"
        )


def test_fake_client_follows_its_script():
    fake = FakeClient("first", LlmResponse("second", 5, 2), TemporaryError("down"))

    assert fake.generate(model="m", prompt="p").text == "first"
    assert fake.generate(model="m", prompt="q").input_tokens == 5
    with pytest.raises(TemporaryError):
        fake.generate(model="m", prompt="r")
    assert [prompt for _, prompt in fake.calls] == ["p", "q", "r"]
