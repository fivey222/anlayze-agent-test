"""行情：腾讯行情接口 + 解析 + 批量抓取（失败由上层回退到 CSV）。"""

from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass

ENDPOINT = "https://qt.gtimg.cn/q="
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0"
PREFIX = {"SH": "sh", "SZ": "sz", "HK": "hk", "US": "us"}


@dataclass
class Quote:
    ticker: str
    name: str
    price: float
    prev_close: float
    source: str = "live"


def to_tencent_symbol(ticker: str) -> str:
    """600519.SH -> sh600519；00700.HK -> hk00700；AAPL.US -> usAAPL。"""
    if "." not in ticker:
        return ticker.lower()
    code, suffix = ticker.rsplit(".", 1)
    prefix = PREFIX.get(suffix.upper())
    if not prefix:
        raise ValueError(f"未知市场后缀：{ticker}")
    return f"{prefix}{code}"


_LINE = re.compile(r'v_([a-z]+\d+)="([^"]*)"')


def parse_quote(ticker: str, line: str) -> Quote | None:
    """解析 v_sh600519="1~贵州茅台~600519~1532.88~1513.00~..."。"""
    match = _LINE.search(line)
    if not match:
        return None
    fields = match.group(2).split("~")
    if len(fields) < 5:
        return None
    try:
        price = float(fields[3])
        prev_close = float(fields[4])
    except (TypeError, ValueError):
        return None
    return Quote(ticker=ticker, name=fields[1] or ticker, price=price, prev_close=prev_close)


def fetch_quotes(tickers: list[str], timeout: float = 8.0) -> dict[str, Quote]:
    """一次请求拿多只股票；返回 {ticker: Quote}，拿不到的不在结果里。"""
    if not tickers:
        return {}
    symbols = [to_tencent_symbol(t) for t in tickers]
    url = ENDPOINT + ",".join(symbols)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        text = response.read().decode("gbk", "ignore")

    lines = [line for line in text.split(";") if line.strip()]
    quotes: dict[str, Quote] = {}
    for ticker, line in zip(tickers, lines):
        quote = parse_quote(ticker, line)
        if quote is not None:
            quotes[ticker] = quote
    return quotes
