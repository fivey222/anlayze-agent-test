"""联网搜索：Bing RSS（无需 key），失败回退 Bing HTML。"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Literal

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0"
TIMEOUT = 15.0


@dataclass
class Hit:
    title: str
    url: str
    content: str


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read().decode("utf-8", "ignore")


def _clean(fragment: str) -> str:
    fragment = re.sub(r"^<!\[CDATA\[|\]\]>$", "", fragment.strip())
    fragment = re.sub(r"<[^>]+>", "", fragment)
    fragment = (
        fragment.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    return re.sub(r"\s+", " ", fragment).strip()


def _bing_rss(query: str, max_results: int, topic: str) -> list[Hit]:
    endpoint = (
        "https://www.bing.com/news/search?format=rss&q="
        if topic == "news"
        else "https://www.bing.com/search?format=rss&q="
    )
    text = _fetch(endpoint + urllib.parse.quote(query))
    hits: list[Hit] = []
    for raw in re.findall(r"<item>(.*?)</item>", text, re.S):
        link = re.search(r"<link>(.*?)</link>", raw, re.S)
        if not link:
            continue
        title = re.search(r"<title>(.*?)</title>", raw, re.S)
        desc = re.search(r"<description>(.*?)</description>", raw, re.S)
        hits.append(
            Hit(
                title=_clean(title.group(1)) if title else "",
                url=_clean(link.group(1)),
                content=_clean(desc.group(1)) if desc else "",
            )
        )
        if len(hits) >= max_results:
            break
    return hits


def _bing_html(query: str, max_results: int) -> list[Hit]:
    text = _fetch("https://www.bing.com/search?q=" + urllib.parse.quote(query))
    hits: list[Hit] = []
    for block in re.findall(r'<li class="b_algo"(.*?)</li>', text, re.S):
        link = re.search(r'<h2>\s*<a[^>]+href="(http[^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not link:
            continue
        snippet = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        hits.append(
            Hit(
                title=_clean(link.group(2)),
                url=_clean(link.group(1)),
                content=_clean(snippet.group(1)) if snippet else "",
            )
        )
        if len(hits) >= max_results:
            break
    return hits


def internet_search(
    query: str,
    max_results: int = 3,
    topic: Literal["general", "news", "finance"] = "general",
) -> dict:
    """Run a web search for the given query.

    Args:
        query: The search query string.
        max_results: Maximum number of results to return.
        topic: The topic category for the search.
    """
    hits: list[Hit] = []
    provider = "bing-rss"
    try:
        hits = _bing_rss(query, max_results, topic)
    except Exception:  # noqa: BLE001
        hits = []
    if not hits:
        provider = "bing-html"
        hits = _bing_html(query, max_results)
    return {
        "query": query,
        "provider": provider,
        "results": [{"title": h.title, "url": h.url, "content": h.content} for h in hits],
    }
