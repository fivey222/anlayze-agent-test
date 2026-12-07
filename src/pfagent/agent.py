"""能力装配：一个 Agent 同时挂上规划 / 子 Agent / 长期记忆 / 文件系统 / HITL / Skills。"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass

from deepagents import create_deep_agent
from deepagents.backends import (
    CompositeBackend,
    FilesystemBackend,
    StateBackend,
    StoreBackend,
)
from langchain.agents.middleware import TodoListMiddleware, ToolCallRequest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from .config import MAX_EXTRA_CAPITAL, REPORTS, SKILLS_DIR, USER_ID, build_model
from .memory import MEMORY_PATH, namespace, seed_profile
from .tools import (
    apply_add_position,
    compute_metrics,
    fetch_quotes_tool,
    get_portfolio,
    internet_search,
    plan_add_position,
)


@dataclass(frozen=True)
class UserContext:
    user_id: str = USER_ID


@dataclass
class AgentBundle:
    agent: object
    store: InMemoryStore
    backend: CompositeBackend


def writes_to_reports(request: ToolCallRequest) -> bool:
    """只拦 /reports/ 下的写入；草稿路径不拦。"""
    path = request.tool_call["args"].get("file_path", "")
    if not isinstance(path, str):
        return False
    return posixpath.normpath(path).startswith("/reports/")


SYSTEM_PROMPT = f"""你是一位持仓体检助手，服务对象是一位普通个人投资者。

工作方式（必须遵守）：
1. 复杂任务先用 write_todos 列计划，再逐步执行。
2. 需要行情时调用 fetch_quotes 或 compute_metrics，**绝对不能自己编造价格或指标数字**。
3. 需要新闻/风险信息时，把检索任务委派给 news-researcher 子 Agent；
   写完草稿后把草稿交给 risk-reviewer 子 Agent 挑刺，再定稿。
4. 报告必须写入 /reports/ 目录下的 markdown 文件，文件名形如 /reports/report-YYYY-Www.md；
   该路径会触发人工审批，未获批准就不算发布。
5. 报告需要包含：总览、持仓明细、行业暴露、本周要闻、建议动作、数据来源、风险提示。
   其中「数据来源」要写明行情是 live 还是 fallback，「风险提示」要说明这是模拟数据、不构成投资建议。
6. 用户要求加仓时：先调用 plan_add_position 看额度与份额，确认没问题再调用 apply_add_position；
   累计加仓上限是 {MAX_EXTRA_CAPITAL:.0f} 元，超限时如实告诉用户剩余额度。
7. 用户要求记住偏好时（风险偏好、观察名单等）：先 read_file {MEMORY_PATH}，
   再用 edit_file 更新它，保留已有条目；只有写入成功后才说"已记住"。

回答用中文，简洁、具体，点名权重最高的持仓。
"""


def build_agent(*, user_id: str = USER_ID) -> AgentBundle:
    store = InMemoryStore()
    seed_profile(store, user_id=user_id)

    backend = CompositeBackend(
        default=StateBackend(),
        routes={
            "/reports/": FilesystemBackend(root_dir=str(REPORTS), virtual_mode=True),
            "/skills/": FilesystemBackend(root_dir=str(SKILLS_DIR), virtual_mode=True),
            "/memories/": StoreBackend(namespace=namespace),
        },
    )

    agent = create_deep_agent(
        model=build_model(),
        tools=[
            get_portfolio,
            fetch_quotes_tool,
            compute_metrics,
            internet_search,
            plan_add_position,
            apply_add_position,
        ],
        system_prompt=SYSTEM_PROMPT,
        middleware=[TodoListMiddleware()],
        subagents=[
            {
                "name": "news-researcher",
                "description": "检索与持仓相关的新闻、公告与行业风险；需要联网找信息时使用。",
                "system_prompt": (
                    "你是新闻调研员。用 internet_search 查与给定持仓相关的近期新闻与风险，"
                    "返回不超过 3 条要点，每条带标题、一句摘要和来源链接。不要编造链接。"
                ),
                "tools": [internet_search],
            },
            {
                "name": "risk-reviewer",
                "description": "对照用户风险偏好审查报告草稿，指出集中度、行业暴露与措辞问题。",
                "system_prompt": (
                    "你是风险审查员。对照用户画像（风险偏好）检查报告草稿："
                    "集中度是否说明、行业是否过于集中、建议是否与风险偏好冲突、是否缺少风险提示。"
                    "只返回问题清单（最多 3 条），不要重写报告。"
                ),
            },
        ],
        skills=["/skills/"],
        memory=[MEMORY_PATH],
        backend=backend,
        interrupt_on={
            "write_file": {
                "allowed_decisions": ["approve", "edit", "reject"],
                "when": writes_to_reports,
            },
            "apply_add_position": {
                "allowed_decisions": ["approve", "edit", "reject"],
            },
        },
        context_schema=UserContext,
        checkpointer=InMemorySaver(),
        store=store,
    )
    return AgentBundle(agent=agent, store=store, backend=backend)
