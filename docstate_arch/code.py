"""代码源：组件注册名与调用边，以及依赖与结构性事实。"""
from __future__ import annotations

import re

from . import state
from .mermaid import esc

def _requirements() -> dict[str, str]:
    """直接依赖 name==version；找不到清单返回空（调用方标 skipped，不猜）。"""
    out: dict[str, str] = {}
    for path in sorted(state.ROOT.glob("deploy/requirements*.txt")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            m = re.match(r"^([A-Za-z0-9_.\-]+)==([A-Za-z0-9_.\-]+)$", line)
            if m:
                out[m.group(1).lower().replace("_", "-")] = m.group(2)
    return out

def _imported_externals(pkg_dir: str, reqs: dict[str, str]) -> list[str]:
    """某目录里实际 import 且在依赖清单中的外部包——「用什么引擎」的机器判据。"""
    d = state.ROOT / pkg_dir
    if not d.is_dir():
        return []
    found: set[str] = set()
    for path in d.glob("*.py"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for m in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.M):
            name = m.group(1).lower().replace("_", "-")
            if name in reqs:
                found.add(name)
    return sorted(found)

def structural_facts(dep_lines: list[str], cpt_lines: list[str]) -> dict[str, str]:
    """结构性声明：依赖、代码实际用的引擎、容器与服务数、组件数与图节点名。

    计数从已生成的 Mermaid 行反推，不再二次解析源——避免两套解析各说各话。
    """
    reqs = _requirements()
    deps = " · ".join(f"{k} {v}" for k, v in reqs.items()) or "未找到 deploy/requirements*.txt"
    wf = _imported_externals("workflows", reqs)
    gr = _imported_externals("graphs", reqs)
    usage = " · ".join(
        [f"`workflows/` → {'、'.join(wf)}" if wf else "`workflows/` → 未命中依赖清单",
         f"`graphs/` → {'、'.join(gr)}" if gr else "`graphs/` → 未命中依赖清单"])

    compose_n = sum(1 for l in dep_lines if re.match(r'^  c\d+\["', l))
    plist_n = sum(1 for l in dep_lines if re.match(r'^  p\d+\["', l))
    reg_n = sum(1 for l in dep_lines if re.match(r'^  svc\d+_\d+\["', l))
    containers = (f"compose {compose_n} 个服务 · launchd {plist_n} 个 plist · "
                  f"registry 端口 {reg_n} 条")

    def count(kind: str) -> int:
        return sum(1 for l in cpt_lines if l.rstrip().endswith(f"({kind})\"]"))

    nodes = [m.group(1) for l in cpt_lines
             for m in [re.match(r'^  m\d+\["(.+?) \(graph node\)"\]$', l)] if m]
    components = (f"{count('workflow')} workflow · {count('activity')} activity · "
                  f"{len(nodes)} LangGraph 节点"
                  + (f"（{'、'.join(nodes)}）" if nodes else ""))

    return {"deps": deps, "engine_usage": usage,
            "containers": containers, "components": components}

def component_lines() -> tuple[list[str], str]:
    """Component 层：workflow / activity / LangGraph 节点的注册名与真实调用边。"""
    wf_dir, act_dir, graph_dir = state.ROOT / "workflows", state.ROOT / "activities", state.ROOT / "graphs"
    if not wf_dir.is_dir():
        return [], "skipped: 没有 workflows/"

    wf_files = sorted(p for p in wf_dir.glob("*.py") if p.name != "__init__.py")
    if not wf_files:
        return [], "skipped: workflows/ 里没有模块"

    defn_re = re.compile(r'@workflow\.defn(?:\(\s*name="([^"]+)"\s*\))?\s*\nclass\s+([A-Za-z0-9_]+)')
    wf_names: dict[str, str] = {}
    owners: list[tuple[str, int]] = []          # (显示名, 类定义位置)
    calls: list[tuple[int, str, str]] = []      # (调用位置, 类型, 目标)
    for path in wf_files:
        text = path.read_text(encoding="utf-8")
        spans = list(defn_re.finditer(text))
        for m in spans:
            wf_names[m.group(2)] = m.group(1) or m.group(2)
            owners.append((m.group(1) or m.group(2), m.start()))
        for m in re.finditer(r'(?:execute|start)_child_workflow\(\s*([A-Za-z_]+)', text):
            calls.append((m.start(), "child", m.group(1)))
        for m in re.finditer(r'execute_activity\(\s*"([A-Za-z0-9_]+)"', text):
            calls.append((m.start(), "activity", m.group(1)))

    def owner_of(pos: int) -> str:
        cur = None
        for name, start in sorted(owners, key=lambda x: x[1]):
            if start <= pos:
                cur = name
        return cur or "—"

    act_names: list[str] = []
    if act_dir.is_dir():
        for path in sorted(act_dir.glob("*.py")):
            act_names += re.findall(r'@activity\.defn\(\s*name="([A-Za-z0-9_]+)"',
                                    path.read_text(encoding="utf-8"))

    graph_nodes: list[str] = []
    graph_edges: list[tuple[str, str]] = []
    if graph_dir.is_dir():
        for path in sorted(graph_dir.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            graph_nodes += re.findall(r'add_node\(\s*"([A-Za-z0-9_]+)"', text)
            graph_edges += [(a, b) for a, b in
                            re.findall(r'add_edge\(\s*"?([A-Za-z_]+)"?,\s*"?([A-Za-z_]+)"?', text)
                            if a not in ("START", "END") and b not in ("START", "END")]
            # 条件边的出口在第二个参数的路由函数里；显式目标列表才是图的真实出口
            for src, _fn, targets in re.findall(
                    r'add_conditional_edges\(\s*"([A-Za-z_]+)"\s*,\s*([A-Za-z_]+)\s*,\s*\[([^\]]*)\]',
                    text):
                for dst in re.findall(r'"([A-Za-z0-9_]+)"', targets):
                    graph_edges.append((src, dst))

    nodes: list[dict] = []
    seen: set[str] = set()
    for name in sorted(set(wf_names.values())):
        nodes.append({"id": name, "label": f"{name} (workflow)", "deps": []})
        seen.add(name)
    for name in sorted(set(act_names)):
        nodes.append({"id": name, "label": f"{name} (activity)", "deps": []})
        seen.add(name)
    for name in dict.fromkeys(graph_nodes):
        nodes.append({"id": name, "label": f"{name} (graph node)", "deps": []})
        seen.add(name)

    index = {n["id"]: f"m{i}" for i, n in enumerate(nodes)}
    rows: list[str] = []
    groups = [
        ("workflow", [n for n in nodes if n["label"].endswith("(workflow)")]),
        ("activity", [n for n in nodes if n["label"].endswith("(activity)")]),
        ("LangGraph team", [n for n in nodes if n["label"].endswith("(graph node)")]),
    ]
    for gi, (gname, members) in enumerate(groups):
        if not members:
            continue
        rows.append(f'  subgraph mg{gi}["{esc(gname)}"]')
        for n in members:
            rows.append(f'  {index[n["id"]]}["{esc(n["label"])}"]')
        rows.append("  end")

    drawn: set[tuple[str, str]] = set()
    for pos, kind, target in sorted(calls):
        src = owner_of(pos)
        dst = wf_names.get(target, target) if kind == "child" else target
        if src in index and dst in index and (src, dst) not in drawn:
            drawn.add((src, dst))
            rows.append(f"  {index[src]} --> {index[dst]}")
    for src, dst in graph_edges:
        if src in index and dst in index and (src, dst) not in drawn:
            drawn.add((src, dst))
            rows.append(f"  {index[src]} --> {index[dst]}")

    status = (f"ok：workflow {len(set(wf_names.values()))} · activity {len(set(act_names))} · "
              f"graph {len(set(graph_nodes))} · 边 {len(drawn)}")
    return rows, status
