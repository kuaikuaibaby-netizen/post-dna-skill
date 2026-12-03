# Post DNA · 爆款帖拆解与程序化复刻

> 不是让 LLM「模仿帖子」，而是用代码把爆款帖拆成精确的结构化模板，再用程序填充变量、执行跨句约束、生成结构完全一致但内容不同的新帖。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## 这是什么

**Post DNA** 是一个完整的独立 Python 包，用于：

- **拆解 (Deconstruct)**：把一条社交平台爆款短帖拆成结构化 DNA 模板（变量 / 约束 / 叙事弧线 / 情绪功能 / 关系图谱）
- **生成 (Generate)**：从 DNA 模板批量生成内容不同但传播结构完全一致的新帖变体，支持共指传播和备选池随机采样
- **校验 (Validate)**：四道硬防线（视角隔离 → 要素完整度 → 降级防线 → 节奏字数）自动把关每条生成的变体

**原则：零硬编码。** 一切配置从 YAML 来，代码只做执行和编排。

## 安装

```bash
git clone https://github.com/kuaikuaibaby-netizen/post-dna-skill.git
cd post-dna-skill
pip install pyyaml httpx2
```

作为 DSH Skill 安装：

```bash
cp -a post-dna-skill /path/to/project/.agents/skills/post-dna
```

## 快速开始

```bash
# 列出所有 DNA 模板
python3 scripts/dna.py library

# 查看单条 DNA
python3 scripts/dna.py show scarf_regret_v1

# 生成 5 条变体
python3 scripts/dna.py generate scarf_regret_v1 -n 5 --seed 42

# 查看逐句对齐报告
python3 scripts/dna.py report scarf_regret_v1

# 从 stdin 拆解
cat post.txt | python3 scripts/dna.py deconstruct --save
```

## CLI 命令

| 命令 | 用途 |
|---|---|
| `paths` | 仓库路径 + API key 状态 |
| `library` | 列出所有 DNA 模板 |
| `show <id>` | 查看单个 DNA（JSON + YAML + align） |
| `report <id>` | raw ↔ template ↔ align 对齐报告 |
| `validate <id>` | 结构校验 + 对齐 + 生成一条样本 |
| `generate <id>` | 批量生成变体 |
| `deconstruct` | LLM 自动拆解帖子为 DNA |
| `save` | 校验并保存 DNA 到 dna_library |
| `prompt` | 输出拆解 prompt |

## 完整文件结构

```
post-dna-skill/
├── SKILL.md                    # DSH skill 主指令
├── README.md                   # 本文件
│
├── post_dna/                   # 独立 Python 包（核心引擎）
│   ├── models.py               # 完整数据模型（PostDNA/SentenceSlot/SlotValue...）
│   ├── deconstructor.py        # LLM 辅助拆解 + 自动修复
│   ├── generator.py            # 槽位填充生成 + 共指传播
│   ├── validator.py            # 四道防线硬校验
│   ├── template_parser.py      # $变量绑定语法解析器
│   ├── llm_client.py           # LLM 客户端（Qwen Coding）
│   └── paths.py                # 路径解析
│
├── web/post_dna_routes.py      # FastAPI REST 路由（6 个端点）
├── frontend/PostDNALab.tsx     # React 可视化页面
│
├── config/
│   ├── prompts/
│   │   ├── post_dna_deconstructor.md
│   │   └── post_dna_repair.md
│   └── dna_library/            # DNA 模板库（4 条示例）
│
├── scripts/
│   ├── dna.py                  # 统一 CLI
│   └── test_post_dna.py        # E2E 测试
│
└── references/                 # 文档参考
```

## 主流程

```
原始帖子 → Deconstructor (LLM + 校验) → PostDNA (结构化) → 人审 YAML
                                                              │
新帖输出 ← Validator (四道防线) ← Generator (填槽生成) ← DNA YAML
```

## 拆解流程（Deconstructor）

1. 用户粘贴原始帖子文本
2. Deconstructor 读取 `config/prompts/post_dna_deconstructor.md` prompt
3. LLM 返回结构化 DNA JSON（含 raw / align / kind_registry / guardrails）
4. 程序化验证：
   - 逐句逐词还原自检（template + span == raw，逐字相等）
   - 占位符闭环（template 的变量集合 == align 的键集合）
   - kind_registry 覆盖 align 用到的所有 kind
   - narrative_guardrails 强制项齐全
5. **校验失败 → 把错误回喂给 LLM 重写**（最多 3 轮）
6. 通过后人审 → 保存到 `config/dna_library/{dna_id}.yaml`

## 四道防线

| 防线 | 检查内容 | 数据来源 |
|---|---|---|
| 1. 视角隔离 | third_party_hearsay 禁止第一人称 + 转述外壳 | `perspective_mode` + `hearsay_markers` |
| 2. 要素完整度 | 身份张力/空间站位/沉默异常/否认断联/延迟回收 五环齐全 | `element_patterns` |
| 3. 降级防线 | 不含写死悬念/替读者下定论/官方腔开头 | `downgrade_spoilers/moral_closers/official_openers` |
| 4. 节奏字数 | 总字数 40-300，单句 ≤ 60，句式长度差异 ≤ 6x | 硬编码算法 |

## 数据模型（三层体系）

| 层 | 内容 |
|---|---|
| Layer 1: 全局元数据 | topic / viral_drivers / engine_and_fuel / narrative_guardrails |
| Layer 2: 句-词编码 | 每句一个 SentenceSlot，内嵌 SlotValue + AlignmentSpan |
| Layer 3: 关系图谱 | CorefEdge（共指） / ProgressionEdge（递进） / EchoEdge（呼应） |

详见 [references/dna-schema.md](references/dna-schema.md)。

## License

MIT