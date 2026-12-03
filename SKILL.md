---
name: post-dna
description: Deconstruct viral social-media posts into structured DNA templates (variables, constraints, narrative arcs) and programmatically generate variants that pass four hard-validation gates. Use when the user asks to deconstruct a post, generate post variants, validate DNA templates, manage the DNA library, or work with the Post DNA Lab in agent-source.
---

# Post DNA · 爆款帖拆解与程序化复刻

> 核心理念：不是让 LLM「模仿帖子」，而是用代码把爆款帖拆成精确的结构化模板，再用程序填充变量、执行跨句约束、生成结构完全一致但内容不同的新帖。

## Quick start

```bash
# 所有操作通过单一 CLI 完成
python3 .agents/skills/post-dna/scripts/dna.py <command> [options]

# 查看可用 DNA 模板
python3 .agents/skills/post-dna/scripts/dna.py library

# 从模板生成 10 条变体（仅返回通过四道防线的）
python3 .agents/skills/post-dna/scripts/dna.py generate scarf_regret_v1 -n 10 --only-passed

# 校验 DNA 完整性 + 对齐 + 生成一条样本
python3 .agents/skills/post-dna/scripts/dna.py validate scarf_regret_v1

# 查看逐句对齐报告
python3 .agents/skills/post-dna/scripts/dna.py report scarf_regret_v1
```

## Workflows

### 1. 拆解一条新帖子为 DNA

**有 API key 时（自动拆解）**：
```bash
python3 .agents/skills/post-dna/scripts/dna.py deconstruct --file post.txt --save
```
LLM 拆解 → 校验（含最多 3 轮自动修复）→ 通过后写入 `config/dna_library/`。

**无 API key 时（agent 手工拆解）**：
1. 获取拆解 prompt：`python3 .agents/skills/post-dna/scripts/dna.py prompt`
2. 严格按 prompt 产出 PostDNA JSON（详见 [dna-schema.md](references/dna-schema.md)）
3. 校验并入库：`python3 .agents/skills/post-dna/scripts/dna.py save dna.json`

### 2. 生成变体

```bash
# 自动从备选池采样 10 条
python3 .agents/skills/post-dna/scripts/dna.py generate scarf_regret_v1 -n 10

# 手动指定关键变量覆盖
python3 .agents/skills/post-dna/scripts/dna.py generate scarf_regret_v1 -n 5 \
  --overrides '{"S02":{"REL_01":"儿子的钢琴老师"},"S03":{"PROP_FULL":"浅灰色手套"}}'

# 只返回通过校验的，写入文件
python3 .agents/skills/post-dna/scripts/dna.py generate scarf_regret_v1 -n 20 --only-passed --out variants.json
```

### 3. 修改已有 DNA

1. `show` 导出完整 JSON + YAML
2. 编辑 JSON（增补 alternatives、调整 narrative_guardrails 正则）
3. `save` 重新校验并覆盖

## Commands

| 命令 | 用途 |
|---|---|
| `paths` | 显示仓库路径和 API key 状态 |
| `library` | 列出所有 DNA 模板 |
| `show <id>` | 查看单个 DNA（JSON + YAML） |
| `report <id>` | 输出 raw ↔ template ↔ align 对齐报告 |
| `validate <id>` | 校验 DNA 结构 + 对齐 + 生成一条样本 |
| `generate <id>` | 批量生成变体（`-n` 数量，`--seed` 种子，`--overrides` 覆盖） |
| `deconstruct` | LLM 拆解帖子为 DNA（需 CCS_CODING_API_KEY） |
| `save` | 校验并保存 DNA JSON/YAML 到 dna_library |
| `prompt` | 输出拆解 prompt（供 agent 自行产出 JSON） |

## Key rules

- **零硬编码**：所有降级词库、要素检测正则从 DNA YAML 读取，缺配置直接报错，不做兜底。
- **四道防线**：生成变体时自动校验——视角隔离 → 要素完整度 → 降级防线 → 节奏字数，不通过的自动重试（最多 3 次）。
- **备选池自洽**：`save` 时会逐项检查每个 alternatives 替换后是否仍通过门禁，防止「红线只覆盖原文，一换备选词就被打回」。
- **逐词对齐**：每句 `raw` 必须能通过 `template` + `align` 逐字还原，程序校验不通过 = 拒绝入库。

## References

- [PostDNA 完整 Schema 与字段说明](references/dna-schema.md)
- 仓库架构文档：[AGENTS.md](../../../AGENTS.md)