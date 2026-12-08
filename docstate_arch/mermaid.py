"""Mermaid 行的通用处理：Markdown 表解析、反引号清洗、转义与节点编号。"""
from __future__ import annotations

import re

def tables(text: str) -> list[list[list[str]]]:
    """取所有 Markdown 表；每张表 = 表头 + 数据行，单元格已去空白。"""
    tables: list[list[list[str]]] = []
    cur: list[list[str]] = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            cur.append(cells)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables

def plain(text: str) -> str:
    """去掉反引号但保留内容，压掉多余空白。"""
    return re.sub(r"\s+", " ", re.sub(r"`([^`]*)`", r"\1", text)).strip()

def esc(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).replace('"', "'").strip()

def keyed(items: list[dict]) -> list[str]:
    """把节点与边拍平成 Mermaid 行；ID 用 n0/n1，真实 id 只进标签。"""
    index: dict[str, str] = {}
    rows: list[str] = []
    for i, node in enumerate(items):
        k = f"n{i}"
        index[str(node["id"])] = k
        rows.append(f'  {k}["{esc(node["label"])}"]')
    for node in items:
        for dep in node.get("deps") or []:
            if dep in index:
                rows.append(f"  {index[dep]} --> {index[str(node['id'])]}")
    return rows
