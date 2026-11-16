import httpx
import pytest

from app.scraper.http import (
    FetchError,
    PoliteClient,
    RateLimited,
    RobotsDisallowed,
    RobotsUnavailable,
)

PAGE = "https://montreal.ca/en/places/bain-emard"
ROBOTS = "User-agent: *\nDisallow: /*?*mtl_*\n"


class FakeTime:
    """A clock that only moves when the client sleeps, so tests run instantly."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


class Site:
    """A fake montreal.ca: serves robots.txt and one answer per page request."""

    def __init__(self, *answers: httpx.Response | Exception, robots: httpx.Response | None = None):
        self.answers = list(answers)
        self.robots = robots or httpx.Response(200, text=ROBOTS)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/robots.txt":
            return self.robots
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    @property
    def page_requests(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path != "/robots.txt"]


def make_client(site: Site, fake_time: FakeTime | None = None) -> PoliteClient:
    fake_time = fake_time or FakeTime()
    return PoliteClient(
        user_agent="PoolMyFinger/test (+https://example.org)",
        min_interval=3.0,
        transport=httpx.MockTransport(site),
        sleep=fake_time.sleep,
        clock=fake_time.clock,
        jitter=lambda: 0.0,
    )


def test_fetch_returns_the_page_and_its_validators():
    site = Site(httpx.Response(200, text="<html>pool</html>", headers={"ETag": '"v1"'}))

    result = make_client(site).fetch(PAGE)

    assert (result.status, result.html, result.etag) == (200, "<html>pool</html>", '"v1"')
    assert site.page_requests[0].headers["User-Agent"].startswith("PoolMyFinger/")


def test_validators_are_sent_and_a_304_has_no_body():
    site = Site(httpx.Response(304))

    result = make_client(site).fetch(
        PAGE, etag='"v1"', last_modified="Mon, 09 Nov 2026 10:00:00 GMT"
    )

    request = site.page_requests[0]
    assert request.headers["If-None-Match"] == '"v1"'
    assert request.headers["If-Modified-Since"] == "Mon, 09 Nov 2026 10:00:00 GMT"
    assert result.not_modified and result.html is None


def test_disallowed_url_is_never_requested():
    site = Site()

    with pytest.raises(RobotsDisallowed):
        make_client(site).fetch("https://montreal.ca/en/places?mtl_content.lieux.type.code=PISI")

    assert site.page_requests == []


def test_robots_txt_is_fetched_once_per_host():
    site = Site(httpx.Response(200, text="a"), httpx.Response(200, text="b"))
    client = make_client(site)

    client.fetch(PAGE)
    client.fetch(PAGE)

    assert [r.url.path for r in site.requests].count("/robots.txt") == 1


def test_missing_robots_txt_allows_everything():
    site = Site(httpx.Response(200, text="ok"), robots=httpx.Response(404))

    assert make_client(site).fetch(PAGE).status == 200


def test_broken_robots_txt_stops_the_run():
    site = Site(robots=httpx.Response(503))

    with pytest.raises(RobotsUnavailable):
        make_client(site).fetch(PAGE)

    assert site.page_requests == []


def test_requests_are_spaced_out():
    site = Site(httpx.Response(200, text="a"), httpx.Response(200, text="b"))
    fake_time = FakeTime()
    client = make_client(site, fake_time)

    client.fetch(PAGE)  # robots.txt, then the page
    client.fetch(PAGE)

    assert fake_time.sleeps == [3.0, 3.0]  # a wait before every request but the first


def test_server_errors_are_retried_then_succeed():
    site = Site(httpx.Response(502), httpx.ReadTimeout("slow"), httpx.Response(200, text="ok"))

    result = make_client(site).fetch(PAGE)

    assert result.status == 200
    assert len(site.page_requests) == 3


def test_fetch_gives_up_after_the_retries():
    site = Site(httpx.Response(500), httpx.Response(500), httpx.Response(500))

    with pytest.raises(FetchError, match="HTTP 500 after 3 attempts"):
        make_client(site).fetch(PAGE)


@pytest.mark.parametrize("status", [404, 410, 301])
def test_client_errors_and_redirects_are_returned_not_retried(status: int):
    site = Site(httpx.Response(status))

    result = make_client(site).fetch(PAGE)

    assert result.status == status and result.html is None
    assert len(site.page_requests) == 1


def test_rate_limit_stops_the_run():
    site = Site(httpx.Response(429, headers={"Retry-After": "120"}))

    with pytest.raises(RateLimited, match="Retry-After: 120"):
        make_client(site).fetch(PAGE)
