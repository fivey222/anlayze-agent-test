"""指标：纯函数，不碰网络、不碰模型，便于单测。"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Holding:
    ticker: str
    name: str
    sector: str
    shares: float
    ref_price: float
    cost: float


def load_portfolio(path: str | Path) -> list[Holding]:
    rows: list[Holding] = []
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                Holding(
                    ticker=row["ticker"].strip(),
                    name=row["name"].strip(),
                    sector=row["sector"].strip(),
                    shares=float(row["shares"]),
                    ref_price=float(row["ref_price"]),
                    cost=float(row["cost"]),
                )
            )
    return rows


def effective_holdings(base: list[Holding], additions: list[dict]) -> list[Holding]:
    """基线 + 加仓（按加权成本合并），返回新的 Holding 列表。"""
    by_ticker: dict[str, dict] = {
        h.ticker: {
            "name": h.name,
            "sector": h.sector,
            "shares": h.shares,
            "cost_amount": h.shares * h.cost,
            "ref_price": h.ref_price,
        }
        for h in base
    }
    for item in additions:
        ticker = item["ticker"]
        if ticker not in by_ticker:
            continue
        shares = float(item["shares"])
        amount = float(item["amount"])
        slot = by_ticker[ticker]
        slot["shares"] += shares
        slot["cost_amount"] += amount

    result: list[Holding] = []
    for ticker, slot in by_ticker.items():
        shares = slot["shares"]
        cost = slot["cost_amount"] / shares if shares else 0.0
        result.append(
            Holding(
                ticker=ticker,
                name=slot["name"],
                sector=slot["sector"],
                shares=shares,
                ref_price=slot["ref_price"],
                cost=cost,
            )
        )
    return result


def build_snapshot(holdings: list[Holding], quotes: dict | None = None) -> dict:
    """把持仓 + 行情换算成报告需要的全部指标。"""
    quotes = quotes or {}
    positions = []
    for h in holdings:
        quote = quotes.get(h.ticker)
        if quote is not None and getattr(quote, "price", 0) > 0:
            price, source = quote.price, "live"
        else:
            price, source = h.ref_price, "fallback"
        market_value = h.shares * price
        pnl = (price - h.cost) * h.shares
        positions.append(
            {
                "ticker": h.ticker,
                "name": h.name,
                "sector": h.sector,
                "shares": round(h.shares, 4),
                "price": round(price, 3),
                "cost": round(h.cost, 3),
                "market_value": round(market_value, 2),
                "pnl": round(pnl, 2),
                "pnl_pct": round((price - h.cost) / h.cost, 4) if h.cost else None,
                "source": source,
            }
        )

    total = sum(p["market_value"] for p in positions)
    for p in positions:
        p["weight"] = round(p["market_value"] / total, 4) if total else 0.0

    weights = sorted((p["weight"] for p in positions), reverse=True)
    hhi = round(sum(w * w for w in weights), 4)
    sector: dict[str, float] = {}
    for p in positions:
        sector[p["sector"]] = round(sector.get(p["sector"], 0.0) + p["weight"], 4)

    return {
        "total_value": round(total, 2),
        "position_count": len(positions),
        "positions": sorted(positions, key=lambda p: p["weight"], reverse=True),
        "hhi": hhi,
        "top1_weight": weights[0] if weights else 0.0,
        "top3_weight": round(sum(weights[:3]), 4),
        "sector_exposure": dict(sorted(sector.items(), key=lambda kv: kv[1], reverse=True)),
        "sources": sorted({p["source"] for p in positions}),
        "total_pnl": round(sum(p["pnl"] for p in positions), 2),
    }


def concentration_label(hhi: float) -> str:
    if hhi < 0.15:
        return "分散"
    if hhi <= 0.30:
        return "中等"
    return "集中"
