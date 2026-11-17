"""The only code that talks to montreal.ca: a slow, honest, robots-respecting client.

- Checks robots.txt (fetched once per host) before every request.
- Waits between requests, identifies itself, and sends conditional requests so an
  unchanged page costs the city a 304 with no body.
- Retries timeouts and 5xx a couple of times; never retries a 4xx.

Synchronous on purpose: at one request every few seconds, concurrency would buy nothing.
"""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Self
from urllib.parse import urlsplit

import httpx

from app.scraper.robots import RobotsRules


class StopRun(Exception):
    """The whole run must stop: carrying on could break the site's rules."""


class RobotsDisallowed(StopRun):
    pass


class RobotsUnavailable(StopRun):
    pass


class RateLimited(StopRun):
    pass


class FetchError(Exception):
    """One page couldn't be fetched (network trouble or a server error). Others may work."""


@dataclass(frozen=True)
class FetchResult:
    url: str
    status: int
    html: str | None  # None unless status is 200
    etag: str | None
    last_modified: str | None

    @property
    def not_modified(self) -> bool:
        return self.status == 304


class PoliteClient:
    def __init__(
        self,
        *,
        user_agent: str,
        min_interval: float = 3.0,
        timeout: float = 20.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = lambda: random.uniform(0.0, 0.5),
    ) -> None:
        self.user_agent = user_agent
        self._min_interval = min_interval
        self._max_retries = max_retries
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._last_request_at: float | None = None
        self._robots: dict[str, RobotsRules] = {}
        self._http = httpx.Client(
            headers={"User-Agent": user_agent, "Accept": "text/html", "Accept-Language": "en"},
            timeout=timeout,
            # A redirect is reported, not followed: a moved page means the seed list
            # needs a human to update it.
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def fetch(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FetchResult:
        """Fetch one page. Pass the validators from the last fetch to allow a 304."""
        if not self._robots_for(url).allows(self.user_agent, url):
            raise RobotsDisallowed(f"robots.txt disallows {url}")
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        response = self._get(url, headers)
        return FetchResult(
            url=url,
            status=response.status_code,
            html=response.text if response.status_code == 200 else None,
            etag=response.headers.get("ETag"),
            last_modified=response.headers.get("Last-Modified"),
        )

    def _robots_for(self, url: str) -> RobotsRules:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            try:
                response = self._get(f"{host}/robots.txt", {})
            except FetchError as error:
                raise RobotsUnavailable(f"can't read {host}/robots.txt: {error}") from error
            if response.status_code == 200:
                self._robots[host] = RobotsRules.parse(response.text)
            elif 400 <= response.status_code < 500:
                # RFC 9309: no robots.txt means no restrictions.
                self._robots[host] = RobotsRules.allow_all()
            else:
                raise RobotsUnavailable(f"{host}/robots.txt answered HTTP {response.status_code}")
        return self._robots[host]

    def _get(self, url: str, headers: dict[str, str]) -> httpx.Response:
        problem = "no attempt made"
        for attempt in range(self._max_retries + 1):
            if attempt:
                self._sleep(5.0 * 2 ** (attempt - 1))  # back off: 5s, 10s, ...
            self._wait_for_turn()
            try:
                response = self._http.get(url, headers=headers)
            except httpx.TransportError as error:  # timeouts, connection errors
                problem = type(error).__name__
                continue
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "unknown")
                raise RateLimited(f"{url} answered 429 (Retry-After: {retry_after})")
            if response.status_code >= 500:
                problem = f"HTTP {response.status_code}"
                continue
            return response
        raise FetchError(f"{problem} after {self._max_retries + 1} attempts")

    def _wait_for_turn(self) -> None:
        if self._last_request_at is not None:
            wait = self._last_request_at + self._min_interval + self._jitter() - self._clock()
            if wait > 0:
                self._sleep(wait)
        self._last_request_at = self._clock()
