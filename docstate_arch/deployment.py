"""部署源：compose 的 services/ports 与 launchd plist 的 Label/--port。"""
from __future__ import annotations

import re
import plistlib

from . import state
from .mermaid import esc

def compose_lines() -> tuple[list[str], str]:
    files = sorted(state.ROOT.glob("compose*.yml")) + sorted(state.ROOT.glob("compose*.yaml"))
    if not files:
        return [], "skipped: 没有 compose*.yml"
    out: list[str] = []
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            return [], f"skipped: 读不到 {path.name}（{type(exc).__name__}）"
        in_services = False
        service: str | None = None
        in_ports = False
        ports: list[str] = []
        file_nodes: list[str] = []

        def flush() -> None:
            """一个服务收尾时落一行；端口并进同一节点，不重复造 ID。"""
            nonlocal service, ports
            if not service:
                return
            suffix = f" :{','.join(dict.fromkeys(ports))}" if ports else ""
            file_nodes.append(
                f'  c{len(out) + len(file_nodes) + 1}["{esc(service + suffix)}"]')
            service, ports = None, []

        for raw in lines:
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            indent = len(raw) - len(raw.lstrip())
            body = raw.strip()
            if indent == 0:
                if in_services:
                    flush()
                in_services = body.rstrip() == "services:"
                service, in_ports = None, False
                ports = []
                continue
            if not in_services:
                continue
            if indent == 2 and body.endswith(":"):
                flush()
                service = body[:-1].strip("\"'")
                in_ports = False
                ports = []
                continue
            if service and body.rstrip() == "ports:" and indent >= 4:
                in_ports = True
                continue
            if in_ports and body.startswith("-"):
                m = re.search(r":(\d+):\d+", body) or re.search(r"(\d{2,5})\s*$", body)
                if m:
                    ports.append(m.group(1))
                continue
            if service and indent <= 2 and not body.startswith("-"):
                in_ports = False
        if in_services:
            flush()
        if file_nodes:
            gid = re.sub(r"[^0-9A-Za-z_]", "_", path.stem)
            out.append(f'  subgraph cp{gid}["{esc(path.name)}"]')
            out.extend(file_nodes)
            out.append("  end")
    return out, "ok" if out else "skipped: services 块结构对不上"

def deploy_lines() -> tuple[list[str], str]:
    """launchd plist：Label 与显式 --port。模板里有占位符就计数上报，不猜端口。"""
    d = state.ROOT / "deploy"
    if not d.is_dir():
        return [], "skipped: 没有 deploy/"
    files = sorted([*d.glob("*.plist"), *d.glob("*.plist.template")])
    if not files:
        return [], "skipped: deploy/ 里没有 plist"
    nodes: list[str] = []
    bad = 0
    for path in files:
        try:
            with path.open("rb") as fh:
                data = plistlib.load(fh)
        except Exception:
            bad += 1
            continue
        label = str(data.get("Label") or path.stem)
        port = ""
        args = [str(a) for a in (data.get("ProgramArguments") or [])]
        for i, arg in enumerate(args):
            m = re.search(r"--port[= ](\d{2,5})", arg)
            if m:
                port = f" :{m.group(1)}"
                break
            # launchd 常把选项与值拆成两个元素：--port 3920
            if arg == "--port" and i + 1 < len(args) and args[i + 1].isdigit():
                port = f" :{args[i + 1]}"
                break
        nodes.append(f'  p{len(nodes)}["{esc(label + port)}"]')
    if not nodes:
        return [], f"skipped: {len(files)} 个 plist 都解析失败（含占位符的模板？）"
    out = ['  subgraph dp["launchd"]', *nodes, "  end"]
    status = f"ok：{len(nodes)} 个 plist" + (f"，{bad} 个解析失败" if bad else "")
    return out, status
