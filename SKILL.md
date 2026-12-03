---
name: post-dna
description: Deconstruct viral social-media posts into structured DNA templates (variables, constraints, narrative arcs) and programmatically generate variants that pass four hard-validation gates. Use when the user asks to deconstruct a post, generate post variants, validate DNA templates, manage the DNA library, or work with the Post DNA Lab in agent-source.
---

# Post DNA · 爆款帖拆解与程序化复刻

> **核心理念**：不是让 LLM「模仿帖子」，而是用代码把爆款帖拆成精确的结构化模板，再用程序填充变量、执行跨句约束、生成结构完全一致但内容不同的新帖。
>
> 本 skill 是一个**完整独立包**，包含全部 Python 模块、Web API、前端页面、配置文件和示例模板，安装即可运行。

## 文件地图

```
post-dna-skill/
├── SKILL.md                          # DSH skill 主指令文件
├── README.md                         # 使用说明
│
├── post_dna/                         # 独立 Python 包（核心引擎）
│   ├── __init__.py                   # 包入口，导出所有公共 API
│   ├── models.py                     # 完整数据模型（PostDNA/SentenceSlot/SlotValue/RelationGraph...）
│   ├── deconstructor.py              # LLM 辅助拆解器（prompt → JSON → PostDNA，含自动修复）
│   ├── generator.py                  # 槽位填充生成器（变量替换 + 共指传播 + alternatives 采样）
│   ├── validator.py                  # 四道防线硬校验（视角/要素/降级/节奏）
│   ├── template_parser.py            # $变量 绑定语法解析器（{$name=value} / {$name}）
│   ├── llm_client.py                 # LLM 客户端（Qwen Coding via Anthropic 协议）
│   └── paths.py                      # 路径解析（自动探测 config 目录）
│
├── web/
│   └── post_dna_routes.py            # FastAPI REST 路由（6 个端点）
│
├── frontend/
│   └── PostDNALab.tsx                # React 可视化页面（DNA Lab）
│
├── config/
│   ├── prompts/
│   │   ├── post_dna_deconstructor.md # 拆解 prompt（LLM 指令）
│   │   └── post_dna_repair.md        # 校验失败修复 prompt
│   └── dna_library/                  # DNA 模板库（4 条示例 YAML）
│       ├── scarf_regret_v1.yaml
│       ├── scarf_regret_v2.yaml
│       ├── scarf_denial_regret.yaml
│       └── intern_resignation_wine_spill.yaml
│
├── scripts/
│   ├── dna.py                        # 统一 CLI（9 个子命令）
│   └── test_post_dna.py              # 端到端验证脚本
│
└── references/
    ├── dna-schema.md                 # PostDNA 完整 Schema 参考
    ├── architecture.md               # 架构设计文档（AGENTS.md）
    └── engines.md                    # ★ 心理发动机分类与可扩展题材目录
```

## Quick start

```bash
# 安装：clone 到任意位置，Python 3.10+ 即可
git clone https://github.com/kuaikuaibaby-netizen/post-dna-skill.git
cd post-dna-skill

# 依赖：pyyaml, httpx2（LLM 调用需要）
pip install pyyaml httpx2

# 列出已有 DNA 模板
python3 scripts/dna.py library

# 从模板生成 10 条变体（仅返回通过四道防线的）
python3 scripts/dna.py generate scarf_regret_v1 -n 10 --only-passed

# 校验 DNA 完整性 + 对齐 + 生成一条样本
python3 scripts/dna.py validate scarf_regret_v1
```

## 主流程

```
┌──────────┐    ┌──────────────┐    ┌───────────┐    ┌──────────┐
│ 原始帖子  │ → │ Deconstructor │ → │ PostDNA    │ → │ 人审 YAML │
│ (粘贴)   │    │ (LLM + 校验)  │    │ (结构化)   │    │ (入库)    │
└──────────┘    └──────────────┘    └───────────┘    └──────────┘
                                                           │
                                                           ▼
┌──────────┐    ┌──────────────┐    ┌───────────┐    ┌──────────┐
│ 新帖输出  │ ← │ Validator    │ ← │ Generator  │ ← │ DNA YAML │
│ (N 条)   │    │ (四道防线)   │    │ (填槽生成)  │    │ (模板)   │
└──────────┘    └──────────────┘    └───────────┘    └──────────┘
```

## 两种工作流

### 有 API key（自动拆解）

```bash
# 配置 .env
echo 'CCS_CODING_API_KEY=your-key' > .env

# 一键拆解 + 校验 + 入库
python3 scripts/dna.py deconstruct --file post.txt --save
```

LLM 拆解 → 逐词对齐校验 → 四道防线校验 → 失败则自动修复（最多 3 轮）→ 通过后写入 `config/dna_library/`。

### 无 API key（agent 手工拆解）

```bash
# 1. 获取拆解 prompt
python3 scripts/dna.py prompt

# 2. agent 严格按 prompt + references/dna-schema.md 产出 PostDNA JSON

# 3. 校验并入库
python3 scripts/dna.py save dna.json
```

## 零硬编码原则

所有降级词库、红线、要素检测规则从 YAML 配置读取。**代码不做兜底，缺配置直接报错。** 详见 [references/architecture.md](references/architecture.md)。

## 四道防线

| 防线 | 检查 | 数据来源 |
|---|---|---|
| 1. 视角隔离 | 转述外壳完整性 | `perspective_mode` + `hearsay_markers` |
| 2. 要素完整度 | 五环（身份/空间/沉默/否认/延迟回收）齐全 | `element_patterns` |
| 3. 降级防线 | 不含写死悬念/说教/官方腔 | `downgrade_*` |
| 4. 节奏字数 | 总字数 40-300，单句 ≤60 | 硬编码算法 |

## 依赖

- Python 3.10+
- `pyyaml` — YAML 序列化
- `httpx2` — LLM API 调用（仅 deconstruct 需要）
- `fastapi` + `pydantic` — Web API（可选，仅启动 Web 服务时需要）
- `react` + `tailwindcss` — 前端页面（可选）

## References

- [PostDNA Schema 参考](references/dna-schema.md) — 完整字段定义、约束与自检清单
- [架构设计文档](references/architecture.md) — 配置化原则、修改检查清单