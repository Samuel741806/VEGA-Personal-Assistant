"""Web search with optional Tavily/Serper keys and keyless Bing fallback."""

from __future__ import annotations

import base64
import html
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from .config import settings

MAX_RESULTS = 5
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
}


def _clean_bing_url(url: str) -> str:
    if "bing.com/ck/a" not in url:
        return url
    try:
        target = parse_qs(urlparse(url).query).get("u", [""])[0]
        if target.startswith("a1"):
            payload = target[2:]
            payload += "=" * (-len(payload) % 4)
            decoded = base64.urlsafe_b64decode(payload).decode("utf-8")
            if decoded.startswith("http"):
                return decoded
    except (ValueError, UnicodeDecodeError):
        pass
    return url


def _strip_tags(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


async def _bing(query: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=BROWSER_HEADERS) as client:
        response = await client.get("https://www.bing.com/search", params={"q": query, "setlang": "en-IN"})
        response.raise_for_status()
        body = response.text

    results: list[dict[str, str]] = []
    for chunk in re.split(r'<li class="b_algo"', body)[1:]:
        link = re.search(
            r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            chunk,
            re.DOTALL | re.IGNORECASE,
        )
        if not link:
            continue
        url = _clean_bing_url(html.unescape(link.group(1)).strip())
        title = _strip_tags(link.group(2))
        snippet_match = re.search(
            r'<p[^>]*class="[^"]*b_lineclamp[^"]*"[^>]*>(.*?)</p>',
            chunk,
            re.DOTALL | re.IGNORECASE,
        ) or re.search(r"<p[^>]*>(.*?)</p>", chunk, re.DOTALL | re.IGNORECASE)
        snippet = _strip_tags(snippet_match.group(1)) if snippet_match else ""
        if title and url.startswith("http"):
            results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= MAX_RESULTS:
            break

    return {"provider": "bing", "results": results, "answer": ""}


class _DuckDuckGoParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._mode: str | None = None
        self._buffer: list[str] = []
        self._href = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        attributes = {key: value or "" for key, value in attrs}
        classes = attributes.get("class", "")
        if "result__a" in classes:
            self._mode = "title"
            self._buffer = []
            self._href = attributes.get("href", "")
        elif "result__snippet" in classes:
            self._mode = "snippet"
            self._buffer = []
            if self.results and not self.results[-1].get("snippet"):
                self.results[-1]["_snippet_pending"] = "1"

    def handle_data(self, data: str) -> None:
        if self._mode:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or not self._mode:
            return
        text = html.unescape(" ".join("".join(self._buffer).split()))
        if self._mode == "title" and text:
            self.results.append({"title": text, "url": _clean_ddg_url(self._href), "snippet": ""})
        elif self._mode == "snippet" and text and self.results:
            self.results[-1]["snippet"] = text[:400]
        self._mode = None
        self._buffer = []


def _clean_ddg_url(href: str) -> str:
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    if "uddg=" in href:
        try:
            query = parse_qs(urlparse(href).query)
            return unquote(query.get("uddg", [""])[0])
        except ValueError:
            return href
    return href


def _clean_results(results: list[dict[str, Any]]) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    for item in results:
        url = str(item.get("url") or item.get("link") or "").strip()
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        snippet = re.sub(
            r"\s+",
            " ",
            str(item.get("snippet") or item.get("content") or ""),
        ).strip()
        if not title or not url:
            continue
        cleaned.append({"title": title[:200], "url": url[:500], "snippet": snippet[:600]})
        if len(cleaned) >= MAX_RESULTS:
            break
    return cleaned


async def _tavily(query: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            json={
                "api_key": settings.tavily_api_key,
                "query": query,
                "search_depth": "basic",
                "max_results": MAX_RESULTS,
                "include_answer": True,
            },
        )
        response.raise_for_status()
        data = response.json()
    return {
        "provider": "tavily",
        "results": _clean_results(data.get("results", [])),
        "answer": (data.get("answer") or "").strip(),
    }


async def _serper(query: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"},
            json={"q": query, "num": MAX_RESULTS},
        )
        response.raise_for_status()
        data = response.json()
    results = data.get("organic", [])
    answer = ""
    if data.get("answerBox"):
        answer = data["answerBox"].get("answer") or data["answerBox"].get("snippet") or ""
    return {"provider": "serper", "results": _clean_results(results), "answer": answer}


async def _duckduckgo(query: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=BROWSER_HEADERS) as client:
        response = await client.get("https://html.duckduckgo.com/html/", params={"q": query})
        response.raise_for_status()
        body = response.text
    parser = _DuckDuckGoParser()
    parser.feed(body)
    results = []
    for item in parser.results:
        item.pop("_snippet_pending", None)
        if item.get("url"):
            results.append(item)
        if len(results) >= MAX_RESULTS:
            break
    return {"provider": "duckduckgo", "results": _clean_results(results), "answer": ""}


async def search_web(query: str) -> dict[str, Any]:
    """Return ``{provider, results, answer, ok}``; never raises."""
    query = query.strip()[:300]
    if not query:
        return {"provider": settings.search_provider, "results": [], "answer": "", "ok": False}

    try:
        if settings.tavily_api_key:
            data = await _tavily(query)
        elif settings.serper_api_key:
            data = await _serper(query)
        else:
            try:
                data = await _bing(query)
            except (httpx.HTTPError, ValueError, KeyError):
                data = {"provider": "bing", "results": [], "answer": ""}
            if not data["results"]:
                try:
                    alternate = await _duckduckgo(query)
                    if alternate["results"]:
                        data = alternate
                except (httpx.HTTPError, ValueError, KeyError):
                    pass
    except (httpx.HTTPError, ValueError, KeyError):
        data = {"provider": settings.search_provider, "results": [], "answer": ""}

    data["ok"] = bool(data.get("results") or data.get("answer"))
    return data
