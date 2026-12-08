"""跨模块共享的运行期状态；由 CLI 在 main() 里按 --root 赋值。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(".")
SLUG = ""
OUT = Path("facts/architecture.json")
# registry 源的配置：默认值服务本 vault，其它仓库用 CLI 覆盖（不写死在解析逻辑里）
CFG: dict = {"registry": None, "marker": "90-system/infrastructure-registry.md",
             "keywords": ("端口", "子域")}
