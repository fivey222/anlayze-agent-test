"""指标与行情解析的纯函数测试（不需要模型、不需要网络）。"""

from __future__ import annotations

import math

import pytest

from pfagent.config import PORTFOLIO_CSV
from pfagent.metrics import (
    Holding,
    build_snapshot,
    concentration_label,
    effective_holdings,
    load_portfolio,
)
from pfagent.quotes import Quote, parse_quote, to_tencent_symbol


def test_fixture_total_is_exactly_10000():
    holdings = load_portfolio(PORTFOLIO_CSV)
    total = sum(h.shares * h.ref_price for h in holdings)
    # 分位舍入容差：3.3784 股 × 74.00 元只为凑整 10,000.00
    assert math.isclose(total, 10_000.0, rel_tol=0, abs_tol=0.01)


def test_snapshot_without_quotes_uses_fallback_and_sums_to_10000():
    snapshot = build_snapshot(load_portfolio(PORTFOLIO_CSV), {})
    assert snapshot["total_value"] == pytest.approx(10_000.0, abs=0.01)
    assert snapshot["sources"] == ["fallback"]
    assert sum(p["weight"] for p in snapshot["positions"]) == pytest.approx(1.0, abs=1e-6)
    assert sum(snapshot["sector_exposure"].values()) == pytest.approx(1.0, abs=1e-6)


def test_snapshot_with_live_quotes_uses_live_price():
    holdings = load_portfolio(PORTFOLIO_CSV)
    quotes = {"600036.SH": Quote("600036.SH", "招商银行", 44.0, 43.0)}
    snapshot = build_snapshot(holdings, quotes)
    row = next(p for p in snapshot["positions"] if p["ticker"] == "600036.SH")
    assert row["price"] == 44.0
    assert row["source"] == "live"
    assert snapshot["total_value"] > 10_000.0


def test_hhi_single_holding_is_one():
    only = [Holding("600519.SH", "贵州茅台", "白酒", 1, 1000.0, 900.0)]
    snapshot = build_snapshot(only, {})
    assert snapshot["hhi"] == 1.0
    assert snapshot["top1_weight"] == 1.0
    assert concentration_label(snapshot["hhi"]) == "集中"


def test_pnl_sign_and_pct():
    holdings = [
        Holding("A.SH", "赚", "测试", 10, 120.0, 100.0),
        Holding("B.SH", "亏", "测试", 10, 80.0, 100.0),
    ]
    snapshot = build_snapshot(holdings, {})
    by_ticker = {p["ticker"]: p for p in snapshot["positions"]}
    assert by_ticker["A.SH"]["pnl"] == pytest.approx(200.0)
    assert by_ticker["A.SH"]["pnl_pct"] == pytest.approx(0.2)
    assert by_ticker["B.SH"]["pnl"] == pytest.approx(-200.0)
    assert snapshot["total_pnl"] == pytest.approx(0.0)


def test_empty_portfolio_does_not_divide_by_zero():
    snapshot = build_snapshot([], {})
    assert snapshot["total_value"] == 0
    assert snapshot["hhi"] == 0
    assert snapshot["positions"] == []


def test_effective_holdings_merges_additions_with_weighted_cost():
    base = [Holding("600036.SH", "招商银行", "银行", 100, 40.0, 30.0)]
    merged = effective_holdings(base, [{"ticker": "600036.SH", "amount": 4000.0, "shares": 100, "price": 40.0}])
    row = merged[0]
    assert row.shares == pytest.approx(200)
    # 加权成本 = (100*30 + 4000) / 200 = 35
    assert row.cost == pytest.approx(35.0)


def test_effective_holdings_ignores_unknown_ticker():
    base = [Holding("600036.SH", "招商银行", "银行", 100, 40.0, 30.0)]
    merged = effective_holdings(base, [{"ticker": "999999.SH", "amount": 100.0, "shares": 1, "price": 100.0}])
    assert len(merged) == 1


@pytest.mark.parametrize(
    "ticker,expected",
    [
        ("600519.SH", "sh600519"),
        ("000858.SZ", "sz000858"),
        ("00700.HK", "hk00700"),
        ("AAPL.US", "usAAPL"),
    ],
)
def test_ticker_mapping(ticker, expected):
    assert to_tencent_symbol(ticker) == expected


def test_unknown_suffix_rejected():
    with pytest.raises(ValueError):
        to_tencent_symbol("600519.CN")


def test_parse_quote_line():
    line = 'v_sh600519="1~贵州茅台~600519~1532.88~1513.00~1518.00~43230~24019~19211"'
    quote = parse_quote("600519.SH", line)
    assert quote is not None
    assert quote.name == "贵州茅台"
    assert quote.price == pytest.approx(1532.88)
    assert quote.prev_close == pytest.approx(1513.00)


def test_parse_quote_handles_garbage():
    assert parse_quote("600519.SH", 'v_sh600519=""') is None
    assert parse_quote("600519.SH", "v_sh600519=\"1~x~600519~abc~1.0\"") is None
    assert parse_quote("600519.SH", "not a quote line") is None
