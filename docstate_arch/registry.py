"""登记表源：按 slug 过滤行、按表头关键词选表，标题作子图分组。"""
from __future__ import annotations

from pathlib import Path

from . import state
from .mermaid import plain
from .mermaid import esc

def _find_vault(start: Path, marker: str) -> Path | None:
    """按结构找含 marker 的 vault 根，不按目录名猜。"""
    rel = Path(marker)
    for base in (start, *start.parents):
        if (base / rel).is_file():
            return base
        try:
            for child in base.iterdir():
                if child.is_dir() and (child / rel).is_file():
                    return child
        except OSError:
            continue
    return None

def registry_lines() -> tuple[list[str], str]:
    if state.CFG["registry"]:
        path = Path(state.CFG["registry"])
        if not path.is_file():
            return [], f"skipped: --registry 指向的文件不存在（{path}）"
    else:
        vault = _find_vault(state.ROOT, str(state.CFG["marker"]))
        if vault is None:
            return [], f"skipped: 找不到含 {state.CFG['marker']} 的 vault"
        path = vault / str(state.CFG["marker"])
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [], f"skipped: 读不到 registry（{type(exc).__name__}）"

    # 表与其上方最近的标题绑定，标题作为 Mermaid 子图分组
    raw = text.splitlines()
    spans: list[tuple[str, list[list[str]]]] = []
    heading = "服务"
    i = 0
    while i < len(raw):
        line = raw[i]
        if line.lstrip().startswith("#"):
            heading = line.lstrip("# ").strip()
        if line.lstrip().startswith("|"):
            block: list[list[str]] = []
            while i < len(raw) and raw[i].lstrip().startswith("|"):
                block.append([c.strip() for c in raw[i].strip().strip("|").split("|")])
                i += 1
            spans.append((heading, block))
            continue
        i += 1

    groups: dict[str, list[str]] = {}
    for name, table in spans:
        if not table or len(table) < 3:
            continue
        header = " ".join(table[0])
        if not any(k in header for k in state.CFG["keywords"]):
            continue  # 变更日志等其它表自动排除
        for row in table[2:]:
            if state.SLUG not in " ".join(row):
                continue
            first = row[0].strip("` ")
            if not first:
                continue
            bucket = groups.setdefault(name, [])
            key = f"svc{len(bucket)}_{len(groups)}"
            if first.isdigit():
                # 端口行：第一列端口、第二列服务名
                label = plain(row[1]) if len(row) > 1 else first
                if not label:
                    continue
                bucket.append(f'  {key}["{esc(f"{label} :{first}")}"]')
            else:
                # 子域行：第一列子域、第二列本地源服务——两者才是节点与边
                bucket.append(f'  {key}["{esc(plain(first))}"]')
                target = plain(row[1]) if len(row) > 1 else ""
                if target and target != plain(first):
                    tkey = f"svc{len(bucket)}_{len(groups)}"
                    bucket.append(f'  {tkey}["{esc(target)}"]')
                    bucket.append(f"  {key} --> {tkey}")

    out: list[str] = []
    for idx, (name, nodes) in enumerate(groups.items()):
        if not nodes:
            continue
        out.append(f'  subgraph sg{idx}["{esc(name)}"]')
        out.extend(nodes)
        out.append("  end")
    return out, ("ok" if out else
                 f"skipped: 没有命中 {state.SLUG} 且表头含 {'/'.join(state.CFG['keywords'])} 的行")
