# Post DNA · 爆款帖拆解与程序化复刻

> 不是让 LLM「模仿帖子」，而是用代码把爆款帖拆成精确的结构化模板，再用程序填充变量、执行跨句约束、生成结构完全一致但内容不同的新帖。

## 这是什么

Post DNA 是一个 **DeepSeek Harness Skill**，用于：

- **拆解**：把一条社交平台爆款短帖拆成结构化 DNA 模板（变量/约束/叙事弧线/情绪功能）
- **生成**：从 DNA 模板批量生成内容不同但传播结构完全一致的新帖变体
- **校验**：四道硬防线（视角隔离 → 要素完整度 → 降级防线 → 节奏字数）自动把关

## 快速开始

```bash
# 前置条件：可访问 agent-source 项目（脚本自动探测或通过 POST_DNA_ROOT 指定）
git clone https://github.com/kuaikuaibaby-netizen/post-dna-skill.git
cp -a post-dna-skill /path/to/agent-source/.agents/skills/post-dna
# 或放到 ~/.agents/skills/post-dna（全局可用）

# 列出所有 DNA 模板
python3 scripts/dna.py library

# 从模板生成 5 条变体
python3 scripts/dna.py generate scarf_regret_v1 -n 5 --seed 42 --only-passed

# 查看逐句对齐报告
python3 scripts/dna.py report scarf_regret_v1
```

## CLI 命令

| 命令 | 用途 |
|---|---|
| `paths` | 仓库路径 + API key 状态 |
| `library` | 列出所有 DNA 模板 |
| `show <id>` | 查看单个 DNA（JSON + YAML + align） |
| `report <id>` | raw ↔ template ↔ align 对齐报告 |
| `validate <id>` | 结构校验 + 对齐 + 生成样本 |
| `generate <id>` | 批量生成变体（`-n` / `--seed` / `--overrides` / `--only-passed`） |
| `deconstruct` | LLM 自动拆解（需 CCS_CODING_API_KEY） |
| `save` | 校验并保存 DNA 到 dna_library |
| `prompt` | 输出拆解 prompt（无 API key 时给 agent 用） |

## 文件结构

```
post-dna-skill/
├── SKILL.md                    # DSH skill 主指令文件
├── README.md                   # 本文件
├── scripts/
│   └── dna.py                  # 统一 CLI（9 个子命令）
└── references/
    └── dna-schema.md           # PostDNA 完整 Schema 参考
```

## 两种工作流

### 有 API key（自动拆解）
```bash
python3 scripts/dna.py deconstruct --file post.txt --save
```
LLM 拆解 → 最多 3 轮自动修复 → 四道防线校验 → 通过后写入 `dna_library`。

### 无 API key（agent 手工拆解）
```bash
# 1. 获取拆解 prompt
python3 scripts/dna.py prompt

# 2. agent 按 prompt 产出 PostDNA JSON（参考 references/dna-schema.md）

# 3. 校验并入库
python3 scripts/dna.py save dna.json
```

## 依赖

- Python 3.10+
- `agent-source` 项目（`agent_source/post_dna` 模块）
- `pyyaml`、`httpx2`（agent-source 的依赖）

## License

MIT