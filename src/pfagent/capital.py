"""加仓额度：纯函数 + 追加写盘。额度校验必须在这里，不能只靠提示词。"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .config import MAX_EXTRA_CAPITAL


def load_additions(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return [
            {
                "date": row["date"],
                "ticker": row["ticker"],
                "amount": float(row["amount"]),
                "price": float(row["price"]),
                "shares": float(row["shares"]),
                "note": row.get("note", ""),
            }
            for row in csv.DictReader(handle)
        ]


def total_added(additions: list[dict]) -> float:
    return round(sum(float(item["amount"]) for item in additions), 2)


def remaining_capital(additions: list[dict]) -> float:
    return round(MAX_EXTRA_CAPITAL - total_added(additions), 2)


def validate_addition(
    *,
    ticker: str,
    amount: float,
    additions: list[dict],
    known_tickers: set[str],
    price: float,
) -> tuple[bool, str]:
    """返回 (是否允许, 说明)。所有拒绝原因都用中文，便于直接回给模型。"""
    if amount <= 0:
        return False, "加仓金额必须大于 0。"
    if price <= 0:
        return False, f"{ticker} 没有可用价格，无法计算加仓份额。"
    if ticker not in known_tickers:
        return False, f"{ticker} 不在当前持仓里；本工具只支持对已持仓标的加仓。"
    remaining = remaining_capital(additions)
    if amount > remaining:
        return False, (
            f"超过加仓额度：本次 {amount:.2f} 元，剩余额度 {remaining:.2f} 元"
            f"（累计上限 {MAX_EXTRA_CAPITAL:.0f} 元）。请调低金额或先说明用途。"
        )
    return True, f"额度校验通过：本次 {amount:.2f} 元，剩余 {remaining - amount:.2f} 元。"


def plan_addition(
    *,
    ticker: str,
    amount: float,
    price: float,
    additions: list[dict],
    known_tickers: set[str],
) -> dict:
    """校验 + 计算加仓后的份额。"""
    ok, message = validate_addition(
        ticker=ticker,
        amount=amount,
        additions=additions,
        known_tickers=known_tickers,
        price=price,
    )
    shares = round(amount / price, 4) if ok and price else 0.0
    return {
        "ok": ok,
        "message": message,
        "ticker": ticker,
        "amount": round(amount, 2),
        "price": round(price, 3),
        "shares": shares,
        "remaining_after": round(remaining_capital(additions) - (amount if ok else 0.0), 2),
    }


def append_addition(
    path: str | Path,
    *,
    ticker: str,
    amount: float,
    price: float,
    shares: float,
    note: str = "",
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists() or path.stat().st_size == 0
    with open(path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(["date", "ticker", "amount", "price", "shares", "note"])
        writer.writerow([date.today().isoformat(), ticker, f"{amount:.2f}", f"{price:.3f}", f"{shares:.4f}", note])
