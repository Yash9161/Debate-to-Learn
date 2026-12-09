"""Polite HTTP fetching for the course-catalogue collector (standard library only).

* robots.txt of every host is read first and obeyed (a missing robots.txt, HTTP 404, allows;
  any other failure to read it blocks the host, to be safe);
* a fixed pause between requests to the same host;
* an identifying User-Agent, timeouts and a size limit;
* no retries, no cookies, no JavaScript, no attempt to get past bot challenges.
"""
from __future__ import annotations

import time
import urllib.error
import urllib.request
import urllib.robotparser
from typing import Callable
from urllib.parse import urlsplit

USER_AGENT = "DeepLearnEdu-catalog/1.0 (academic course-recommendation project; polite crawler)"
MAX_BYTES = 8 * 1024 * 1024


class FetchError(Exception):
    def __init__(self, url: str, reason: str):
        super().__init__(f"{url}: {reason}")
        self.url, self.reason = url, reason


class Disallowed(FetchError):
    pass


# opener(url, user_agent, timeout) -> (status, body_bytes). Injected in tests.
Opener = Callable[[str, str, float], tuple[int, bytes]]


def urllib_opener(url: str, user_agent: str, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "text/html,application/xml,*/*;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:  # noqa: S310 (https URLs from the fixed source list)
            data = res.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise FetchError(url, "response too large")
            return res.status, data
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(url, f"network error: {getattr(exc, 'reason', exc)}") from None


class PoliteFetcher:
    def __init__(self, *, delay: float = 1.0, timeout: float = 30.0, opener: Opener = urllib_opener,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
                 user_agent: str = USER_AGENT):
        self.delay, self.timeout, self.opener = delay, timeout, opener
        self.sleep, self.clock, self.user_agent = sleep, clock, user_agent
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last: dict[str, float] = {}
        self.requests = 0

    def _wait(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            remaining = self.delay - (self.clock() - last)
            if remaining > 0:
                self.sleep(remaining)
        self._last[host] = self.clock()

    def _raw(self, url: str) -> tuple[int, bytes]:
        self._wait(urlsplit(url).netloc)
        self.requests += 1
        return self.opener(url, self.user_agent, self.timeout)

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            try:
                status, body = self._raw(f"{host}/robots.txt")
            except FetchError:
                status, body = 0, b""
            if status == 404:
                rp = urllib.robotparser.RobotFileParser()
                rp.parse([])                               # no robots.txt: everything allowed
            elif status == 200:
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(body.decode("utf-8", errors="replace").splitlines())
            else:
                rp = None                                  # unknown: do not crawl this host
            self._robots[host] = rp
        return self._robots[host]

    def allowed(self, url: str) -> bool:
        rp = self._robots_for(url)
        return rp is not None and rp.can_fetch(self.user_agent, url)

    def get(self, url: str) -> str:
        if not url.startswith("https://"):
            raise FetchError(url, "only https URLs are fetched")
        if not self.allowed(url):
            raise Disallowed(url, "not allowed by the site's robots.txt (or robots.txt could not be read)")
        status, body = self._raw(url)
        if status != 200:
            raise FetchError(url, f"HTTP {status}")
        return body.decode("utf-8", errors="replace")
