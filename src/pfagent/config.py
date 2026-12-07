"""路径、模型与全局常量。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
REPORTS = DATA / "reports"
PORTFOLIO_CSV = DATA / "portfolio.csv"
ADDITIONS_CSV = DATA / "additions.csv"
WATCHLIST_CSV = DATA / "watchlist.csv"
SKILLS_DIR = ROOT / "skills"
RUNS = ROOT / "runs"

USER_ID = (os.getenv("PF_USER_ID") or "local-user").strip()

# 基准总市值：持仓 CSV 的 shares × ref_price 恰好等于这个数
REF_TOTAL_VALUE = 10_000.0
# 允许的额外加仓额度上限（累计）
MAX_EXTRA_CAPITAL = 100_000.0


def build_model(*, temperature: float = 0) -> ChatOpenAI:
    siliconflow = (os.getenv("SILICONFLOW_API_KEY") or "").strip()
    if siliconflow:
        return ChatOpenAI(
            model=os.getenv("MODEL_NAME") or "Qwen/Qwen2.5-7B-Instruct",
            api_key=siliconflow,
            base_url=os.getenv("SILICONFLOW_BASE_URL") or "https://api.siliconflow.cn/v1",
            temperature=temperature,
        )
    return ChatOpenAI(
        model=os.getenv("MODEL_NAME") or "deepseek-flash",
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL") or None,
        temperature=temperature,
    )
