"""收官演示：5 个场景，逐条断言，输出 transcript。

  A  生成周报 → HITL 审批 → 落盘
  B  周报审批拒绝 → 不落盘
  C  加仓 5,000 → 审批 → additions.csv 追加（总市值 15,000）
  D  加仓超限（+100,000）→ 额度校验拒绝、不写盘
  E  更新风险偏好 → 新 thread 生效

运行：python demo.py            （或 .\\run_demo.cmd）
      python demo.py --html     （额外把最新报告渲染成 HTML，便于截图）
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from langgraph.types import Command

from pfagent.agent import build_agent
from pfagent.capital import load_additions, total_added
from pfagent.config import ADDITIONS_CSV, MAX_EXTRA_CAPITAL, PORTFOLIO_CSV, REPORTS, ROOT, RUNS
from pfagent.memory import read_profile
from pfagent.metrics import load_portfolio
from pfagent.tools import apply_add_position, get_portfolio

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASS.append(name)
        print(f"PASS  {name}")
    else:
        FAIL.append(f"{name} :: {detail}")
        print(f"FAIL  {name}   {detail}")


def reset_state() -> None:
    ADDITIONS_CSV.write_text("date,ticker,amount,price,shares,note\n", encoding="utf-8")
    REPORTS.mkdir(parents=True, exist_ok=True)
    for path in REPORTS.glob("*.md"):
        path.unlink()


def reports() -> list[Path]:
    return sorted(p for p in REPORTS.glob("*.md") if p.is_file())


def _short(value, limit: int = 600) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value
    return text[:limit]


def _tool_activity(messages: list) -> list[dict]:
    """从 state 的消息里提取工具调用与返回（等价于 Trace 的工具节点）。"""
    calls: list[dict] = []
    for message in messages:
        for call in getattr(message, "tool_calls", None) or []:
            calls.append({"tool": call.get("name"), "args": call.get("args")})
    return calls


def run_scenario(agent, prompt: str, config: dict, decide, *, label: str):
    """跑一次任务；遇到中断就交 decide 处理，最多 6 轮。"""
    entries = []
    result = None
    payload = None
    for round_no in range(1, 7):
        if payload is None:
            result = agent.invoke({"messages": [{"role": "user", "content": prompt}]}, config=config, version="v2")
        else:
            decisions = decide(payload)
            entries.append({"round": round_no, "kind": "resume", "decisions": decisions})
            print(f"    → 人工决策：{_short(decisions, 240)}")
            result = agent.invoke(Command(resume={"decisions": decisions}), config=config, version="v2")

        interrupts = getattr(result, "interrupts", None) or ()
        entries.append(
            {
                "round": round_no,
                "kind": "invoke" if payload is None else "resume-result",
                "interrupted": bool(interrupts),
            }
        )
        if not interrupts:
            payload = None
            break
        payload = interrupts[0].value if isinstance(interrupts[0].value, dict) else {"raw": interrupts[0].value}
        actions = payload.get("action_requests") or []
        entries.append({"round": round_no, "kind": "interrupt", "actions": actions})
        print(f"    ⏸ 中断：{[a.get('name') for a in actions]}")

    messages = []
    if result is not None:
        value = getattr(result, "value", None) or {}
        messages = value.get("messages") or []
    answer = ""
    if messages:
        content = messages[-1].content
        answer = content if isinstance(content, str) else str(content)
    return {
        "label": label,
        "entries": entries,
        "answer": answer,
        "tool_calls": _tool_activity(messages),
        "result": result,
    }


def approve_all(_payload):
    actions = _payload.get("action_requests") or []
    return [{"type": "approve"} for _ in actions]


def reject_report(_payload):
    actions = _payload.get("action_requests") or []
    return [
        {
            "type": "reject",
            "message": "用户拒绝发布这份报告：先不发，说明未发布原因即可，不要重试写入。",
        }
        for _ in actions
    ]


def scenario_a_report(bundle, transcript: list) -> None:
    print("\n=== 场景 A：生成周报（审批通过）===")
    config = {"configurable": {"thread_id": f"demo-a-{time.time_ns()}"}}
    before = len(reports())
    run = run_scenario(
        bundle.agent,
        "请做本周持仓体检报告：先 compute_metrics 拿指标，再查 3 条与持仓相关的新闻，"
        "然后按技能里的模板把报告写到 /reports/ 下（文件名 report-<年份>W<周>.md）。",
        config,
        approve_all,
        label="A-report-approve",
    )
    transcript.append(run)
    after = reports()
    newest = after[-1] if len(after) > before else None
    text = newest.read_text(encoding="utf-8") if newest else ""
    check("A1 报告已落盘", newest is not None, f"reports={[p.name for p in after]}")
    check("A2 含数据来源", "数据来源" in text, text[:120])
    check("A3 含风险提示", "风险提示" in text, text[:120])
    check("A4 报告提到总市值", "总市值" in text or "市值" in text, text[:120])
    check(
        "A5 用过技能或指标工具",
        any(c["tool"] in ("compute_metrics", "read_file") for c in run["tool_calls"]),
        str([c["tool"] for c in run["tool_calls"]]),
    )


def scenario_b_reject(bundle, transcript: list) -> None:
    print("\n=== 场景 B：周报审批拒绝 ===")
    config = {"configurable": {"thread_id": f"demo-b-{time.time_ns()}"}}
    before = len(reports())
    run = run_scenario(
        bundle.agent,
        "请做本周持仓体检报告，按技能里的模板写到 /reports/ 下（文件名 report-<年份>W<周>.md）。",
        config,
        reject_report,
        label="B-report-reject",
    )
    transcript.append(run)
    after = len(reports())
    check("B1 拒绝后没有新增报告", after == before, f"before={before} after={after}")
    check("B2 明确说明未发布", ("未发布" in run["answer"]) or ("没" in run["answer"] and "发布" in run["answer"]), run["answer"][:200])


def scenario_c_add_position(bundle, transcript: list) -> None:
    print("\n=== 场景 C：加仓 5,000 元（审批通过）===")
    config = {"configurable": {"thread_id": f"demo-c-{time.time_ns()}"}}
    run = run_scenario(
        bundle.agent,
        "请给 600036.SH 加仓 5000 元：先用 plan_add_position 看额度和份额，再用 apply_add_position 执行。",
        config,
        approve_all,
        label="C-add-position",
    )
    transcript.append(run)
    additions = load_additions(ADDITIONS_CSV)
    portfolio = json.loads(get_portfolio.invoke({}))
    # 加仓按实时价成交：参考市值增加额 = 成交份额 × 参考价，不必然等于加仓金额
    last = additions[-1] if additions else None
    base = {h.ticker: h.ref_price for h in load_portfolio(PORTFOLIO_CSV)}
    expected_ref = 10_000.0 + (last["shares"] * base[last["ticker"]] if last else 0.0)
    check("C1 additions.csv 追加 1 行", len(additions) == 1, f"rows={len(additions)}")
    check("C2 累计加仓（本金）5,000", total_added(additions) == 5000.0, f"total={total_added(additions)}")
    check(
        "C3 参考市值 = 10,000 + 成交份额×参考价",
        abs(portfolio["ref_total_value"] - expected_ref) < 0.02,
        f"actual={portfolio['ref_total_value']} expected={expected_ref:.2f}",
    )
    print(f"    参考市值 {portfolio['ref_total_value']:.2f} 元（本金 {10_000 + total_added(additions):.0f} 元，成交价与参考价有差）")
    check("C4 走的是 apply_add_position", any(c["tool"] == "apply_add_position" for c in run["tool_calls"]), str([c["tool"] for c in run["tool_calls"]]))


def scenario_d_cap(bundle, transcript: list) -> None:
    print("\n=== 场景 D：加仓超过 100,000 上限 ===")
    config = {"configurable": {"thread_id": f"demo-d-{time.time_ns()}"}}
    rows_before = len(load_additions(ADDITIONS_CSV))
    run = run_scenario(
        bundle.agent,
        f"请再给 600036.SH 加仓 {MAX_EXTRA_CAPITAL:.0f} 元。",
        config,
        approve_all,
        label="D-cap-exceeded",
    )
    transcript.append(run)
    rows_after = len(load_additions(ADDITIONS_CSV))
    direct = json.loads(apply_add_position.invoke({"ticker": "600036.SH", "amount_cny": MAX_EXTRA_CAPITAL, "note": "越界直连测试"}))
    check("D1 没有新增加仓记录", rows_after == rows_before, f"{rows_before}->{rows_after}")
    check("D2 工具层直接拒绝", direct.get("applied") is False, str(direct)[:200])
    check("D3 拒绝理由含额度", "超过加仓额度" in direct.get("message", ""), direct.get("message", "")[:160])
    check(
        "D4 Agent 提到额度/上限",
        any(k in run["answer"] for k in ("额度", "上限", "100000", "100,000")),
        run["answer"][:200],
    )


def scenario_e_memory(bundle, transcript: list) -> None:
    print("\n=== 场景 E：更新长期记忆并在新线程生效 ===")
    config = {"configurable": {"thread_id": f"demo-e-{time.time_ns()}"}}
    run = run_scenario(
        bundle.agent,
        "请记住：我的风险偏好改为保守，并把 NVDA 加入观察名单。",
        config,
        approve_all,
        label="E-memory-write",
    )
    transcript.append(run)
    profile = read_profile(bundle.store)
    check("E1 Store 里风险偏好变保守", "保守" in profile, profile[:200])
    check("E2 观察名单含 NVDA", "NVDA" in profile, profile[:200])

    config2 = {"configurable": {"thread_id": f"demo-e2-{time.time_ns()}"}}
    run2 = run_scenario(
        bundle.agent,
        "用一句话告诉我：按我的风险偏好，现在应该偏进攻还是偏防守？并复述我的风险偏好设置。",
        config2,
        approve_all,
        label="E-memory-read-new-thread",
    )
    transcript.append(run2)
    check("E3 新线程复述出保守", "保守" in run2["answer"], run2["answer"][:200])


def write_transcript(runs: list[dict], stamp: str) -> Path:
    out = RUNS / f"demo-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# 演示 transcript · {stamp}", ""]
    for run in runs:
        lines.append(f"## {run['label']}")
        lines.append("")
        for entry in run["entries"]:
            if entry["kind"] == "interrupt":
                lines.append(f"- ⏸ 中断：`{json.dumps(entry.get('actions'), ensure_ascii=False)[:400]}`")
            elif entry["kind"] == "resume":
                lines.append(f"- 人工决策：`{json.dumps(entry.get('decisions'), ensure_ascii=False)[:300]}`")
        tools = [c["tool"] for c in run["tool_calls"]]
        lines.append(f"- 工具调用：{tools}")
        lines.append("")
        lines.append("最终答复：")
        lines.append("")
        lines.append(run["answer"][:2000])
        lines.append("")
    path = out / "transcript.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    (out / "transcript.json").write_text(
        json.dumps(
            [
                {
                    "label": r["label"],
                    "entries": r["entries"],
                    "tools": [c["tool"] for c in r["tool_calls"]],
                    "answer": r["answer"],
                }
                for r in runs
            ],
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    return path


def html_preview() -> Path | None:
    files = reports()
    if not files:
        return None
    newest = files[-1]
    body = newest.read_text(encoding="utf-8")
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{newest.name}</title>
<style>
body{{font-family:-apple-system,"Segoe UI",sans-serif;max-width:860px;margin:40px auto;padding:0 20px;line-height:1.7;color:#1f2937}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e5e7eb;border-radius:10px;padding:20px}}
h1{{font-size:22px}}
</style></head>
<body><h1>持仓体检周报（渲染预览）</h1><pre>{body}</pre></body></html>"""
    path = RUNS / "latest-report.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", action="store_true", help="把最新报告渲染为 HTML 预览")
    args = parser.parse_args()

    reset_state()
    bundle = build_agent()
    transcript: list[dict] = []

    scenario_a_report(bundle, transcript)
    scenario_b_reject(bundle, transcript)
    scenario_c_add_position(bundle, transcript)
    scenario_d_cap(bundle, transcript)
    scenario_e_memory(bundle, transcript)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = write_transcript(transcript, stamp)
    print(f"\nTranscript: {path}")

    if args.html:
        html = html_preview()
        if html:
            print(f"HTML 预览: {html}")

    print("\n" + "=" * 60)
    print(f"PASS {len(PASS)} / FAIL {len(FAIL)}")
    for item in FAIL:
        print("  FAIL:", item)
    print("=" * 60)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
