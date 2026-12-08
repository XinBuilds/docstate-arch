# docstate-arch

把**已经存在的**代码与配置拍平成一份 facts JSON，供 [docstate](https://github.com/XinBuilds/docstate)
渲染成 Mermaid 架构图，并在源变了而图没刷新时报红。

> 它是 docstate 的**事实生产者**，不是插件：本仓库不 import docstate，
> 契约只有一个 JSON 文件 + `docstate.toml` 里的一行 + 一个模板。
> docstate 自己的边界是「只保证文档与 JSON 一致，不验证 JSON 是否正确」——本仓库补的正是「JSON 怎么来」。

## 解决什么

架构图和状态数字一样会漂：散文里写着「4 个容器」，改完 compose 没人回去更新。
常见做法是画一张图存进文档——那是第二份真相，改代码时必忘。

本工具反过来：**不维护模型，从你本来就在改的东西里推**。
推不出来的（设计意图、为什么这么分）继续写散文，不硬造一份手维护的事实。

## 安装

```bash
pip install docstate-arch     # 或 uv tool install docstate-arch
docstate-arch --help
```

不装也能用：`python3 export_facts.py --root /path/to/project` 从源码直接跑——本仓库零依赖，只要 Python ≥ 3.11。

## 能从哪些源推

| 源 | 推出什么 |
|---|---|
| Markdown 登记表（按 slug 过滤行、按表头关键词选表） | 服务、端口、子域 |
| `compose*.yml` | 服务名与其 `ports:` |
| `deploy/*.plist` | launchd `Label` 与显式 `--port` |
| `workflows/` `activities/` `graphs/` | 组件注册名与真实调用边 |
| `runs/*/plan.json` + `spawn/*.json` + `audit/events.jsonl` | 任务依赖图与终态 |
| `deploy/requirements*.txt` + 上面各源的计数 | 直接依赖、代码实际 import 的引擎、容器与组件数 |

**没有源就不出图**：该源写 `skipped: <原因>`，不猜、不回落；所有源都不可读时非零退出。

## 60 秒示例

```bash
# 1) 产出事实（JSON 落在你自己的项目里）
python3 export_facts.py --root /path/to/project
# → /path/to/project/facts/architecture.json
```

```toml
# 2) vault 侧 docstate.toml（路径相对本文件）
version = 1
dialect = "scalar-v2"
[[facts]]
id = "architecture"
path = "../../project/facts/architecture.json"
[[blocks]]
id = "arch-deployment"
file = "design/views.md"
facts = "architecture"
template = "design/tpl.md"
```

```text
<!-- BEGIN GENERATED: arch-deployment -->
<!-- END GENERATED: arch-deployment -->
```

```bash
# 3) 生成与判红
docstate render
docstate check --strict    # 源变了而块没刷新 → 退出 1
```

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--root` | 必填 | 项目工程区目录；**其目录名即 slug**，用于过滤登记表行 |
| `--run` | 最结构丰富的 run | 指定 `runs/<id>`；缺省优先选有 spawn 记录、任务多的 |
| `--registry` | 自动发现 | 登记表 Markdown 路径 |
| `--registry-marker` | `90-system/infrastructure-registry.md` | 用于向上发现登记表的相对标记 |
| `--table-keywords` | `端口,子域` | 要收的表头关键词，逗号分隔；变更日志表靠它排除 |

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 至少一个源推出内容，JSON 已写 |
| 1 | 所有源都不可读，或 `--root` 不是目录；**不产出**空 JSON |

## 边界

- 只产出 JSON，不渲染、不判 drift——那是 docstate 的活。
- 不验证 JSON 算得对不对；JSON 生产者要有自己的测试（本仓库带 `tests/`）。
- 不画设计意图与 Code 层：意图写散文并带 `路径:行号`，类级结构看源码。
- 解析失败一律显式上报（`skipped` 或计数），不静默给一份看起来正常的空事实。

## 测试

```bash
python3 -m unittest discover -s tests
```

只依赖 Python 标准库（第 18 类 T1：干净机器上按 README 一条命令跑通）。

## License

MIT，见 [LICENSE](LICENSE)。
