#!/usr/bin/env python3
"""docstate-arch 导出器测试（只用标准库；`python3 -m unittest discover -s tests`）。

每个 adapter 至少一正一反：正例证明能推出东西，反例证明推不出来时显式 skipped/非零退出，
不静默给一份看起来正常的空事实。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent
EXPORT = TOOL / "export_facts.py"


def run_export(root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(EXPORT), "--root", str(root), *extra],
        capture_output=True, text=True, check=False,
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


REGISTRY = """# 登记

## 三、本地服务与端口分配

| 端口 | 服务 | launchd label |
|---|---|---|
| 3920 | demo 只读面板 | `com.demo.server` |
| 7233 | demo dev server | — |

## 变更

| 日期 | 版本 | 说明 |
|---|---|---|
| 2026-12-08 | v1 | `projects/demo/` 被提到，但这是变更日志表，不该收 |
"""


class MermaidHelpers(unittest.TestCase):
    """纯函数：不碰文件系统。"""

    def test_plain_keeps_backtick_content(self) -> None:
        sys.path.insert(0, str(TOOL))
        from docstate_arch.mermaid import plain
        self.assertEqual(plain("接口 `/api/runs`（见 `x`）"), "接口 /api/runs（见 x）")

    def test_esc_strips_quotes_and_newlines(self) -> None:
        sys.path.insert(0, str(TOOL))
        from docstate_arch.mermaid import esc
        self.assertEqual(esc('a "b"\n  c'), "a 'b' c")


class FullProject(unittest.TestCase):
    """正例：五类源齐全，计数与结构断言都对。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "demo"
        self.reg = Path(self.tmp.name) / "registry.md"
        write(self.reg, REGISTRY)
        # 同一份内容也放到 marker 路径下，供 --registry 缺省时的自动发现使用
        write(Path(self.tmp.name) / "90-system" / "infrastructure-registry.md", REGISTRY)
        write(self.root / "deploy" / "requirements-runtime.txt",
              "# comment\ntemporalio==1.37.0\nlanggraph==1.2.24\n")
        write(self.root / "compose.cloud.yml", (
            "services:\n"
            "  api:\n"
            "    ports:\n"
            "      - \"127.0.0.1:8080:8080\"\n"
            "      - \"${HOST:-127.0.0.1}:8080:8080\"\n"
            "  worker:\n"))
        write(self.root / "deploy" / "com.demo.server.plist", (
            "<?xml version=\"1.0\"?><plist version=\"1.0\"><dict>"
            "<key>Label</key><string>com.demo.server</string>"
            "<key>ProgramArguments</key><array><string>srv</string>"
            "<string>--port</string><string>3920</string></array>"
            "</dict></plist>"))
        write(self.root / "workflows" / "run.py",
              "from temporalio import workflow\n"
              "@workflow.defn(name=\"run\")\nclass RunWorkflow:\n"
              "    pass\n")
        write(self.root / "workflows" / "tasks.py",
              "from temporalio import workflow\n"
              "@workflow.defn(name=\"tasks\")\nclass TasksWorkflow:\n"
              "    async def run(self):\n"
              "        await workflow.execute_activity(\"verify_task\", {})\n")
        write(self.root / "activities" / "verify.py",
              "from temporalio import activity\n"
              "@activity.defn(name=\"verify_task\")\nasync def verify():\n    pass\n")
        write(self.root / "graphs" / "team.py",
              "g.add_node(\"supervisor\", s)\ng.add_node(\"station\", t)\n"
              "g.add_edge(\"supervisor\", \"station\")\n")
        write(self.root / "runs" / "r1" / "plan.json", json.dumps({
            "tasks": [{"id": "T1", "station": "code", "dependsOn": []},
                      {"id": "T2", "station": "qa", "dependsOn": ["T1"]}]}))
        write(self.root / "runs" / "r1" / "audit" / "events.jsonl",
              json.dumps({"type": "job.finished", "task": "T1",
                          "data": {"status": "passed"}}) + "\n")
        write(self.root / "runs" / "r1" / "spawn" / "S-abc.json", json.dumps({
            "task": {"id": "S-abc", "station": "code", "dependsOn": ["T1"],
                     "parent_id": "T1"}}))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_all_sources_land_in_facts(self) -> None:
        proc = run_export(self.root, "--registry", str(self.reg))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        facts = json.loads((self.root / "facts" / "architecture.json").read_text("utf-8"))
        self.assertEqual(facts["slug"], "demo")
        src = facts["sources"]
        for key in ("registry", "compose", "deploy", "component", "run"):
            self.assertTrue(src[key].startswith("ok"), f"{key}: {src[key]}")

        joined = "\n".join(facts["deployment_lines"])
        self.assertIn("3920", joined)            # registry 收了端口行
        self.assertNotIn("变更日志", joined)      # 变更日志表被表头过滤掉
        self.assertIn("com.demo.server", joined)  # plist 的 Label
        self.assertIn("com.demo.server :3920", joined)  # --port 与值是两个 argv 元素
        self.assertIn("api :8080", joined)        # 端口去重后只剩一个

        comp = "\n".join(facts["component_lines"])
        self.assertIn("(workflow)", comp)
        self.assertIn("(activity)", comp)
        self.assertIn("supervisor (graph node)", comp)

        run = "\n".join(facts["run_lines"])
        self.assertIn("spawn S-abc", run)         # spawn 任务进图
        self.assertIn("T1 (code) ✓", run)         # 状态取自 job.finished

        st = facts["structural"]
        self.assertIn("temporalio 1.37.0", st["deps"])
        self.assertIn("`workflows/` → temporalio", st["engine_usage"])
        self.assertIn("compose 2 个服务", st["containers"])
        self.assertIn("2 workflow", st["components"])

    def test_explicit_registry_marker_equivalent(self) -> None:
        """显式传 marker 与缺省自动发现应得到同一份事实。"""
        a = run_export(self.root, "--registry", str(self.reg))
        self.assertEqual(a.returncode, 0, a.stderr)
        first = (self.root / "facts" / "architecture.json").read_text("utf-8")
        b = run_export(self.root, "--table-keywords", "端口,子域")
        self.assertEqual(b.returncode, 0, b.stderr)
        second = (self.root / "facts" / "architecture.json").read_text("utf-8")
        self.assertEqual(first, second)


class EmptyProject(unittest.TestCase):
    """反例：五类源一个都没有 → 非零退出，不产出「看起来正常」的空事实。"""

    def test_all_sources_missing_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bare"
            write(root / "README.md", "# bare\n")
            proc = run_export(root)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("所有源都不可读", proc.stderr)
            self.assertFalse((root / "facts" / "architecture.json").exists())


class SourceIsolation(unittest.TestCase):
    """单源缺失不拖垮其它源，且原因写进 sources。"""

    def test_only_registry_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # slug 必须与 registry 行里的项目名一致，否则按 slug 过滤会全部落空
            root = Path(tmp) / "demo"
            root.mkdir(parents=True, exist_ok=True)
            reg = Path(tmp) / "r.md"
            write(reg, REGISTRY)
            proc = run_export(root, "--registry", str(reg))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            facts = json.loads((root / "facts" / "architecture.json").read_text("utf-8"))
            self.assertTrue(facts["sources"]["registry"].startswith("ok"))
            self.assertTrue(facts["sources"]["compose"].startswith("skipped"))
            self.assertTrue(facts["sources"]["component"].startswith("skipped"))
            self.assertEqual(facts["component_lines"], [])
            self.assertIn("3920", "\n".join(facts["deployment_lines"]))

    def test_registry_keyword_mismatch_fails_loudly(self) -> None:
        """表头没有配置的关键词 → 显式 skipped 并写明原因；全源皆空则非零退出。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            root.mkdir(parents=True, exist_ok=True)
            reg = Path(tmp) / "r.md"
            write(reg, REGISTRY)
            proc = run_export(root, "--registry", str(reg), "--table-keywords", "不存在的词")
            self.assertEqual(proc.returncode, 1)          # 没有源就不产出空事实
            self.assertIn("不存在的词", proc.stderr)        # 原因写的是配置的关键词，不是写死的
            self.assertFalse((root / "facts" / "architecture.json").exists())


if __name__ == "__main__":
    unittest.main()
