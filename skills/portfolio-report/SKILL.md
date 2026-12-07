---
name: portfolio-report
description: 生成持仓体检周报。当用户要求做持仓检查、持仓周报、组合体检、风险体检或调仓分析时使用此技能。
---

# portfolio-report

## 流程

1. 先用 `compute_metrics` 拿到真实指标（**不要自己心算数字**，也不要编造行情）。
2. 按 `references/metrics.md` 的口径解读：集中度、行业暴露、盈亏。
3. 按 `assets/report-template.md` 的结构写报告。

## 硬规则

- 报告必须写入 `/reports/` 目录下的 `.md` 文件（该路径会触发人工审批）。
- 「数据来源」与「风险提示」两节不能省略。
- 报告里出现的每个数字都必须来自工具返回；行情是 fallback 时要在数据来源里写明。
- 结论要具体到持仓：点名权重最高的 1-2 只，而不是泛泛而谈。
