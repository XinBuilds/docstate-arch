#!/usr/bin/env python3
"""把项目的部署配置、代码结构与 run 日志拍平成 docstate 的 architecture facts JSON。

独立仓库，放 ~/Projects/docstate-arch/（与 ~/Projects/docstate 同级，不进 vault）。
用法：python3 export_facts.py --root <项目工程区目录> [--run <run-id>]
输出：<root>/facts/architecture.json —— vault 里 Mermaid 生成块的唯一事实来源。
退出码：0 导出成功；1 所有源都不可读（部分源缺失不退出，但写进 sources 标明原因）。

实现按源拆在 docstate_arch/ 里；本文件只做参数解析与落盘：
  docstate_arch/registry.py    登记表（按 slug 过滤行、按表头关键词选表）
  docstate_arch/deployment.py  compose 的 services/ports 与 launchd plist
  docstate_arch/code.py        组件注册名与调用边、依赖与结构性事实
  docstate_arch/run.py         plan / spawn / events 拍成任务依赖图
  docstate_arch/mermaid.py     表解析、反引号清洗、转义与节点编号
  docstate_arch/state.py       运行期状态（root / slug / out / registry 配置）

发现规则（不写死项目内容）：
  slug      = --root 的目录名
  registry  = 按 --registry-marker 向上找登记表，或直接给 --registry
  compose   = <root>/compose*.yml 的 services / ports
  deploy    = <root>/deploy/*.plist 的 Label 与显式 --port
  component = <root>/workflows|activities|graphs 的注册名与调用点
  run       = <root>/runs 里同时有 plan.json 与 audit/events.jsonl 的最新目录，或 --run 指定
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from docstate_arch import state
from docstate_arch.code import component_lines, structural_facts
from docstate_arch.deployment import compose_lines, deploy_lines
from docstate_arch.registry import registry_lines
from docstate_arch.run import run_lines


def main() -> int:
    ap = argparse.ArgumentParser(description="把代码与配置拍平成 docstate 的 facts JSON")
    ap.add_argument("--root", required=True,
                    help="项目工程区目录；其目录名即 slug（不写死项目内容）")
    ap.add_argument("--run", default=None, help="指定 run 目录名；缺省取最结构丰富的")
    ap.add_argument("--registry", default=None,
                    help="登记表 Markdown 路径；缺省按 --registry-marker 向上找")
    ap.add_argument("--registry-marker", default=state.CFG["marker"],
                    help=f"用于向上发现登记表的相对标记（默认 {state.CFG['marker']}）")
    ap.add_argument("--table-keywords", default=",".join(state.CFG["keywords"]),
                    help="登记表里要收的表头关键词，逗号分隔（默认 端口,子域）")
    args = ap.parse_args()

    state.ROOT = Path(args.root).resolve()
    if not state.ROOT.is_dir():
        print(f"--root 不是目录：{state.ROOT}", file=sys.stderr)
        return 1
    state.SLUG = state.ROOT.name
    state.OUT = state.ROOT / "facts" / "architecture.json"
    state.CFG["registry"] = args.registry
    state.CFG["marker"] = args.registry_marker
    state.CFG["keywords"] = tuple(k.strip() for k in args.table_keywords.split(",") if k.strip())

    reg_lines, reg_state = registry_lines()
    cmp_lines, cmp_state = compose_lines()
    dpl_lines, dpl_state = deploy_lines()
    cpt_lines, cpt_state = component_lines()
    run_lines_out, run_state, run_id = run_lines(args.run)
    deployment = reg_lines + cmp_lines + dpl_lines

    facts = {
        "slug": state.SLUG,
        "sources": {"registry": reg_state, "compose": cmp_state, "deploy": dpl_state,
                    "component": cpt_state, "run": run_state},
        "deployment_lines": deployment,
        "component_lines": cpt_lines,
        "run_id": run_id,
        "run_lines": run_lines_out,
        "structural": structural_facts(deployment, cpt_lines),
    }
    if not deployment and not cpt_lines and not run_lines_out:
        print(f"所有源都不可读：{facts['sources']}", file=sys.stderr)
        return 1

    state.OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = state.OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(state.OUT)
    print(f"export: {state.OUT.relative_to(state.ROOT)} "
          f"deployment={len(deployment)}行 component={len(cpt_lines)}行 "
          f"run={len(run_lines_out)}行 ({run_id or '—'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
