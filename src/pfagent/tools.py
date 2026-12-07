"""Agent 可调用的 6 个工具：持仓、行情、指标、搜索、加仓计划、加仓落盘。"""

from __future__ import annotations

import json
from datetime import datetime

from langchain.tools import tool

from .capital import (
    append_addition,
    load_additions,
    plan_addition,
    remaining_capital,
    total_added,
)
from .config import ADDITIONS_CSV, MAX_EXTRA_CAPITAL, PORTFOLIO_CSV, REF_TOTAL_VALUE
from .metrics import build_snapshot, concentration_label, effective_holdings, load_portfolio
from .quotes import fetch_quotes as fetch_quotes_impl
from .search import internet_search as internet_search_impl


def _json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _current_price(ticker: str, ref_price: float) -> tuple[float, str]:
    try:
        quotes = fetch_quotes_impl([ticker])
    except Exception:  # noqa: BLE001
        quotes = {}
    quote = quotes.get(ticker)
    if quote is not None and quote.price > 0:
        return quote.price, "live"
    return ref_price, "fallback"


@tool
def get_portfolio() -> str:
    """读取当前持仓（基线 + 已批准的加仓），返回每只持仓的代码、名称、行业、份额、参考价、成本。

    用于了解持仓构成；行情请用 fetch_quotes，指标请用 compute_metrics。
    """
    base = load_portfolio(PORTFOLIO_CSV)
    additions = load_additions(ADDITIONS_CSV)
    holdings = effective_holdings(base, additions)
    rows = [
        {
            "ticker": h.ticker,
            "name": h.name,
            "sector": h.sector,
            "shares": round(h.shares, 4),
            "ref_price": h.ref_price,
            "cost": round(h.cost, 3),
        }
        for h in holdings
    ]
    ref_total = sum(h.shares * h.ref_price for h in holdings)
    return _json(
        {
            "holdings": rows,
            "ref_total_value": round(ref_total, 2),
            "base_total_value": REF_TOTAL_VALUE,
            "additions_count": len(additions),
            "total_added": total_added(additions),
            "remaining_capital": remaining_capital(additions),
            "max_extra_capital": MAX_EXTRA_CAPITAL,
        }
    )


@tool("fetch_quotes")
def fetch_quotes_tool(tickers: str) -> str:
    """批量抓取实时行情。

    Args:
        tickers: 逗号分隔的代码，如 "600036.SH,510300.SH"；支持 SH/SZ/HK/US 后缀。
    """
    wanted = [t.strip() for t in tickers.split(",") if t.strip()]
    try:
        quotes = fetch_quotes_impl(wanted)
    except Exception as exc:  # noqa: BLE001
        return _json({"error": f"行情接口不可用：{exc}", "fallback_required": True, "tickers": wanted})
    return _json(
        {
            "quotes": [
                {
                    "ticker": q.ticker,
                    "name": q.name,
                    "price": q.price,
                    "prev_close": q.prev_close,
                    "source": "live",
                }
                for q in quotes.values()
            ],
            "missing": [t for t in wanted if t not in quotes],
        }
    )


@tool
def compute_metrics() -> str:
    """计算持仓的全部指标（总市值、权重、HHI、Top1/Top3、行业暴露、盈亏）。

    行情取实时价，拿不到时自动回退到参考价并在 sources 里标 fallback。
    """
    base = load_portfolio(PORTFOLIO_CSV)
    additions = load_additions(ADDITIONS_CSV)
    holdings = effective_holdings(base, additions)
    tickers = [h.ticker for h in holdings]
    try:
        quotes = fetch_quotes_impl(tickers)
    except Exception:  # noqa: BLE001
        quotes = {}
    snapshot = build_snapshot(holdings, quotes)
    snapshot["concentration_label"] = concentration_label(snapshot["hhi"])
    snapshot["remaining_capital"] = remaining_capital(additions)
    snapshot["total_added"] = total_added(additions)
    snapshot["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    return _json(snapshot)


@tool
def internet_search(query: str, max_results: int = 3) -> str:
    """搜索互联网，返回标题、链接与摘要（用于查持仓相关新闻/风险）。

    Args:
        query: 搜索关键词。
        max_results: 返回条数，默认 3 条。
    """
    return _json(internet_search_impl(query, max_results=max_results))


@tool
def plan_add_position(ticker: str, amount_cny: float) -> str:
    """规划一笔加仓：校验额度并计算能买多少份额（不写盘、不执行）。

    Args:
        ticker: 已持仓标的代码，如 "600036.SH"。
        amount_cny: 本次加仓金额（人民币元）。
    """
    base = load_portfolio(PORTFOLIO_CSV)
    known = {h.ticker for h in base}
    ref = next((h.ref_price for h in base if h.ticker == ticker), 0.0)
    price, source = _current_price(ticker, ref)
    plan = plan_addition(
        ticker=ticker,
        amount=float(amount_cny),
        price=price,
        additions=load_additions(ADDITIONS_CSV),
        known_tickers=known,
    )
    plan["price_source"] = source
    return _json(plan)


@tool
def apply_add_position(ticker: str, amount_cny: float, note: str = "") -> str:
    """执行一笔加仓：再次校验额度后写入 additions.csv（会触发人工审批）。

    Args:
        ticker: 已持仓标的代码。
        amount_cny: 加仓金额（人民币元）。
        note: 备注，比如加仓理由。
    """
    base = load_portfolio(PORTFOLIO_CSV)
    known = {h.ticker for h in base}
    ref = next((h.ref_price for h in base if h.ticker == ticker), 0.0)
    price, source = _current_price(ticker, ref)
    plan = plan_addition(
        ticker=ticker,
        amount=float(amount_cny),
        price=price,
        additions=load_additions(ADDITIONS_CSV),
        known_tickers=known,
    )
    if not plan["ok"]:
        return _json({"applied": False, **plan})

    append_addition(
        ADDITIONS_CSV,
        ticker=ticker,
        amount=float(amount_cny),
        price=price,
        shares=plan["shares"],
        note=note,
    )
    additions = load_additions(ADDITIONS_CSV)
    return _json(
        {
            "applied": True,
            "ticker": ticker,
            "amount": plan["amount"],
            "price": plan["price"],
            "price_source": source,
            "shares": plan["shares"],
            "total_added": total_added(additions),
            "remaining_capital": remaining_capital(additions),
            "note": note,
        }
    )
