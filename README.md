# 持仓体检周报 Agent（deepagents-capstone）

一个**能跑、能演示**的小项目：读一份模拟持仓（基准总市值 **10,000 元**），拉实时行情、查相关新闻、算组合指标，写一份周报；报告**写入磁盘前必须人工审批**。另外支持**加仓**，累计加仓上限 **100,000 元**，超限由工具层直接拒绝。

> ⚠️ 全部为模拟数据与自动化分析，不构成任何投资建议。

## 快速开始

```powershell
cd D:\project\deepagents-capstone
uv sync                                       # 首次
copy .env.example .env                        # 首次：填入模型 key（或直接用现有 .env）
.\.venv\Scripts\python.exe -m pytest -q       # 27 个纯函数测试，应全绿
.\run_demo.cmd                                # 5 个演示场景，逐条 PASS
```

演示会给每个场景打印 `PASS/FAIL`，并把全过程写入 `runs\demo-<时间戳>\transcript.md`。

## 它用到了课程里的哪些能力（6 项）

| 能力 | 落在哪 | 怎么验证 |
| --- | --- | --- |
| **任务规划** | `src/pfagent/agent.py`（`TodoListMiddleware`） | transcript 里能看到 `write_todos` 首次计划的痕迹；报告流程按计划推进 |
| **子 Agent** | 同文件，`news-researcher`（联网查新闻）与 `risk-reviewer`（对照风险偏好挑刺） | transcript 的工具列表出现 `task`；主上下文只收摘要 |
| **长期记忆** | `src/pfagent/memory.py` + `StoreBackend`，`/memories/profile.md` | 场景 E：写入后 Store 内容变化；**新线程**回答里复述出「保守」 |
| **文件系统** | `CompositeBackend`：`/reports/` → 本地磁盘、`/memories/` → Store、其余 → State | 场景 A 报告真的出现在 `data/reports/`；`/workspace/` 草稿不落盘 |
| **HITL（人工审批）** | `interrupt_on`：`write_file`（仅 `/reports/**`）+ `apply_add_position` | 场景 A/C 暂停 → 批准 → 执行；场景 B 拒绝 → 无文件 |
| **Skills** | `skills/portfolio-report/`（SKILL.md + references + assets） | 启动只注入元数据，命中后才 `read_file` 读正文与模板 |

## 目录结构

```
deepagents-capstone/
├─ data/portfolio.csv      基准持仓（shares × ref_price = 10,000）
├─ data/additions.csv      加仓记录（只追加，不改基线）
├─ data/reports/           生成的周报
├─ skills/portfolio-report/  SKILL.md + references/metrics.md + assets/report-template.md
├─ src/pfagent/
│  ├─ config.py            路径、模型、MAX_EXTRA_CAPITAL=100000
│  ├─ quotes.py            腾讯行情抓取与解析（sh/sz/hk/us）
│  ├─ metrics.py           纯函数：市值/权重/HHI/Top1/Top3/行业/盈亏
│  ├─ capital.py           纯函数：加仓额度校验与落盘
│  ├─ search.py            Bing RSS 搜索（无需 key）
│  ├─ tools.py             6 个 Agent 工具
│  ├─ memory.py            记忆 namespace 与 profile 种子
│  └─ agent.py             能力装配（规划/子 Agent/记忆/文件系统/HITL/Skills）
├─ demo.py                 5 个演示场景 + 断言 + transcript
├─ tests/                  27 个纯函数测试
└─ run_demo.cmd / .ps1     一键演示
```

## 数据与额度规则

- 基准持仓（`data/portfolio.csv`）：6 只标的，`shares × ref_price` **约等于 10,000 元**（分位舍入）；行情接口不可用时回退到 `ref_price`，报告会标 `fallback`。
- 加仓（`data/additions.csv`）：只追加记录，不改基线；有效持仓 = 基线 + 已批准加仓。
- 额度：累计加仓 ≤ **100,000 元**，由 `capital.validate_addition()` 在工具内部强制，**不依赖提示词**；超限返回中文原因与剩余额度。
- 行情来源：腾讯 `qt.gtimg.cn`，一套接口覆盖沪深/港股/美股；`data/watchlist.csv` 里的港美股只用于演示解析，不进入市值。

## 演示场景

| 场景 | 输入 | 期望 |
| --- | --- | --- |
| A | 做本周持仓体检报告 | 中断 → 批准 → `data/reports/*.md` 落盘，含数据来源与风险提示 |
| B | 同 A，第二次 | 中断 → 拒绝 → 不落盘，答复说明未发布 |
| C | 给 600036.SH 加仓 5,000 | 中断 → 批准 → `additions.csv` +1 行，本金 10,000 → 15,000（参考市值按成交价折算，约 14,700） |
| D | 再加 100,000 | 工具层拒绝（超额度），不写盘，说明剩余额度 |
| E | 风险偏好改保守 + NVDA 入观察名单 | Store 更新；新线程复述出「保守」 |

逐场景讲解见 [DEMO.md](DEMO.md)。

## 已知限制

- 记忆用 `InMemoryStore`：**进程退出即丢**，生产要换持久化 Store。
- 行情是实时抓取，接口不可用时自动回退参考价；金额断言（10,000 / 15,000）基于参考价，实时市值会有小幅偏离。
- 演示脚本会重置 `data/additions.csv` 与 `data/reports/`，便于重复演示。
- 单市场（A 股，人民币计价），港美股仅演示行情解析，不做汇率换算。

## 故障排查

| 现象 | 处理 |
| --- | --- |
| `ModuleNotFoundError: pfagent` | 用 `.venv\Scripts\python.exe demo.py`；`demo.py` 已自动把 `src` 加进 `sys.path` |
| 行情全部 fallback | 检查能否访问 `https://qt.gtimg.cn`；离线也能跑，只是报告标 fallback |
| 报告没生成 | 看 transcript 里是否出现 `write_file` 中断；审批拒绝时本来就不写盘 |
| pytest 报临时目录权限 | 测试已改用 `tests/_scratch`，不再依赖系统临时目录 |
