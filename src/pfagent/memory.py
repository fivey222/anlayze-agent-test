"""长期记忆：namespace、profile 种子与读取。"""

from __future__ import annotations

from deepagents.backends.utils import create_file_data
from langgraph.store.base import BaseStore

from .config import USER_ID

MEMORY_PATH = "/memories/profile.md"

DEFAULT_PROFILE = """# 用户画像

- 风险偏好：平衡
- 关注行业：新能源、银行
- 观察名单：无
- 备注：报告用中文，控制篇幅在 600 字以内
"""


def namespace(rt) -> tuple[str, ...]:
    """本地 invoke 靠 rt.context，部署时才有 server_info。"""
    server_info = getattr(rt, "server_info", None)
    if server_info is not None and getattr(server_info, "user", None):
        return (server_info.user.identity, "memories")
    user_id = getattr(getattr(rt, "context", None), "user_id", None) or USER_ID
    return (user_id, "memories")


def seed_profile(store: BaseStore, user_id: str = USER_ID) -> None:
    """只在缺失时写入，避免覆盖上一轮对话积累的偏好。"""
    if store.get((user_id, "memories"), "/profile.md") is None:
        store.put((user_id, "memories"), "/profile.md", create_file_data(DEFAULT_PROFILE))


def read_profile(store: BaseStore, user_id: str = USER_ID) -> str:
    item = store.get((user_id, "memories"), "/profile.md")
    if item is None:
        return ""
    value = item.value or {}
    return value.get("content", "")
