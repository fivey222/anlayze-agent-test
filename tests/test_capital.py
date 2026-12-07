"""加仓额度与落盘测试（纯函数，不需要模型/网络）。"""

from __future__ import annotations

import csv
import uuid
from pathlib import Path

import pytest

from pfagent.capital import (
    append_addition,
    load_additions,
    plan_addition,
    remaining_capital,
    total_added,
    validate_addition,
)
from pfagent.config import MAX_EXTRA_CAPITAL

KNOWN = {"600036.SH", "510300.SH"}


def test_total_and_remaining():
    additions = [{"amount": 30_000.0}, {"amount": 20_000.0}]
    assert total_added(additions) == 50_000.0
    assert remaining_capital(additions) == 50_000.0


def test_exact_cap_is_allowed():
    ok, message = validate_addition(
        ticker="600036.SH",
        amount=MAX_EXTRA_CAPITAL,
        additions=[],
        known_tickers=KNOWN,
        price=40.0,
    )
    assert ok is True
    assert "通过" in message


def test_over_cap_is_rejected_with_remaining():
    ok, message = validate_addition(
        ticker="600036.SH",
        amount=MAX_EXTRA_CAPITAL + 1,
        additions=[],
        known_tickers=KNOWN,
        price=40.0,
    )
    assert ok is False
    assert "超过加仓额度" in message
    assert "100000.00" in message


def test_cumulative_cap_is_enforced():
    additions = [{"amount": 99_999.0}]
    ok, message = validate_addition(
        ticker="600036.SH",
        amount=2.0,
        additions=additions,
        known_tickers=KNOWN,
        price=40.0,
    )
    assert ok is False
    assert "剩余额度 1.00" in message


@pytest.mark.parametrize("amount", [0, -1, -1000])
def test_non_positive_amount_rejected(amount):
    ok, message = validate_addition(
        ticker="600036.SH", amount=amount, additions=[], known_tickers=KNOWN, price=40.0
    )
    assert ok is False
    assert "大于 0" in message


def test_unknown_ticker_rejected():
    ok, message = validate_addition(
        ticker="999999.SH", amount=100.0, additions=[], known_tickers=KNOWN, price=10.0
    )
    assert ok is False
    assert "不在当前持仓" in message


def test_zero_price_rejected():
    ok, message = validate_addition(
        ticker="600036.SH", amount=100.0, additions=[], known_tickers=KNOWN, price=0.0
    )
    assert ok is False
    assert "没有可用价格" in message


def test_plan_addition_computes_shares():
    plan = plan_addition(
        ticker="600036.SH", amount=5_000.0, price=40.0, additions=[], known_tickers=KNOWN
    )
    assert plan["ok"] is True
    assert plan["shares"] == pytest.approx(125.0)
    assert plan["remaining_after"] == pytest.approx(95_000.0)


def _scratch(name: str) -> Path:
    """工作区内的临时目录（不用 pytest tmp_path，避免沙盒临时目录权限问题）。"""
    root = Path(__file__).resolve().parent / "_scratch"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{name}-{uuid.uuid4().hex[:8]}.csv"


def test_append_addition_roundtrip():
    path = _scratch("roundtrip")
    append_addition(path, ticker="600036.SH", amount=5_000.0, price=40.0, shares=125.0, note="测试")
    rows = load_additions(path)
    assert len(rows) == 1
    assert rows[0]["ticker"] == "600036.SH"
    assert rows[0]["amount"] == pytest.approx(5_000.0)
    assert rows[0]["shares"] == pytest.approx(125.0)


def test_append_addition_keeps_header_when_appending():
    path = _scratch("header")
    append_addition(path, ticker="600036.SH", amount=1_000.0, price=40.0, shares=25.0)
    append_addition(path, ticker="510300.SH", amount=2_000.0, price=4.0, shares=500.0)
    with open(path, encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["date", "ticker", "amount", "price", "shares", "note"]
    assert len(rows) == 3

