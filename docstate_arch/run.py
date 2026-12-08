"""run 源：plan / spawn / events 拍成任务依赖图。"""
from __future__ import annotations

import json
from pathlib import Path

from . import state
from .mermaid import keyed

def run_lines(run_arg: str | None) -> tuple[list[str], str, str]:
    runs_dir = state.ROOT / "runs"
    if not runs_dir.is_dir():
        return [], "skipped: 没有 runs/", ""
    candidates = []
    for d in runs_dir.iterdir():
        if d.is_dir() and (d / "plan.json").is_file() and (d / "audit" / "events.jsonl").is_file():
            candidates.append(d)
    if not candidates:
        return [], "skipped: 没有同时含 plan.json 与 audit/events.jsonl 的 run", ""
    if run_arg:
        picked = [d for d in candidates if d.name == run_arg]
        if not picked:
            return [], f"skipped: 找不到 run {run_arg}", ""
        run_dir = picked[0]
    else:
        # 默认选结构最丰富的 run（spawn 记录 > 任务数多 > 最新），单任务 run 图不出信息
        def richness(d: Path) -> tuple[int, int, float]:
            spawn_hits = len(list((d / "spawn").glob("*.json"))) if (d / "spawn").is_dir() else 0
            try:
                n = len(json.loads((d / "plan.json").read_text(encoding="utf-8")).get("tasks") or [])
            except (OSError, json.JSONDecodeError):
                n = 0
            return (1 if spawn_hits else 0, n, d.stat().st_mtime)

        run_dir = max(candidates, key=richness)

    plan = json.loads((run_dir / "plan.json").read_text(encoding="utf-8"))
    status: dict[str, str] = {}
    for raw in (run_dir / "audit" / "events.jsonl").read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        ev = json.loads(raw)
        if ev.get("type") == "job.finished" and ev.get("task"):
            status[str(ev["task"])] = str((ev.get("data") or {}).get("status") or "")

    nodes: list[dict] = []
    seen: set[str] = set()
    for task in plan.get("tasks") or []:
        tid = str(task.get("id") or "")
        if not tid or tid in seen:
            continue
        seen.add(tid)
        st = status.get(tid, "")
        mark = {"passed": " ✓", "failed": " ✗", "blocked": " ⚠"}.get(st, "")
        nodes.append({"id": tid,
                      "label": f"{tid} ({task.get('station') or '—'}){mark}",
                      "deps": [str(d) for d in task.get("dependsOn") or []]})

    spawn_dir = run_dir / "spawn"
    if spawn_dir.is_dir():
        for path in sorted(spawn_dir.glob("*.json")):
            try:
                task = (json.loads(path.read_text(encoding="utf-8")) or {}).get("task") or {}
            except (OSError, json.JSONDecodeError):
                continue
            tid = str(task.get("id") or "")
            if not tid or tid in seen:
                continue
            seen.add(tid)
            deps = [str(d) for d in task.get("dependsOn") or []]
            parent = str(task.get("parent_id") or "")
            if parent and parent not in deps:
                deps.append(parent)
            st = status.get(tid, "")
            mark = {"passed": " ✓", "failed": " ✗", "blocked": " ⚠"}.get(st, "")
            nodes.append({"id": tid,
                          "label": f"spawn {tid} ({task.get('station') or '—'}){mark}",
                          "deps": deps})

    return keyed(nodes), "ok" if nodes else "skipped: plan 里没有任务", run_dir.name
