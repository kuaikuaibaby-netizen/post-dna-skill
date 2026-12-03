# agent-source · Post DNA 系统架构与操作手册

> 原则：**零硬编码。一切配置从 YAML 来，代码只做执行和编排。**

---

## 0. 一句话定位

Post DNA 把一条爆款短帖拆成精确的结构化模板（变量/约束/叙事弧线/情绪功能），
然后用程序填充变量、执行跨句约束、生成结构完全一致但内容不同的新帖。

**不是让 LLM 模仿帖子，而是用代码定义结构，LLM 只用来发现新结构。**

---

## 1. 文件地图

```
agent_source/post_dna/
├── models.py              # 数据模型（PostDNA 及其子结构）
├── generator.py           # 槽位填充生成器（变量替换 + 共指传播）
├── validator.py           # 四道防线硬校验
├── deconstructor.py       # LLM 辅助拆解（prompt → JSON → PostDNA）
├── template_parser.py     # $变量 绑定语法解析器
│
config/
├── dna_library/           # DNA 模板库（每条一个 YAML）
│   ├── scarf_regret_v1.yaml   # 围巾故事 v1（{SLOT_CODE} 语法）
│   └── scarf_regret_v2.yaml   # 围巾故事 v2（{$name=value} 语法）
│
├── prompts/
│   ├── post_dna_deconstructor.md  # 拆解 prompt（LLM 指令，改这里不用改代码）
│   └── post_dna_repair.md         # 校验失败后的修复 prompt
├── gate_rules.yaml        # 全局门禁配置（评分阈值/安全红线）
├── hooks.yaml             # 全局钩子模板库
│
agent_source/web/
├── post_dna_routes.py     # REST API（6 个端点）
│
frontend/src/pages/
├── PostDNALab.tsx         # DNA Lab 可视化页面
│
scripts/
├── test_post_dna.py       # 端到端验证脚本
```

---

## 2. 配置化原则（零硬编码）

### 2.1 什么东西永远不写在代码里

| 类别 | 配置位置 | 说明 |
|---|---|---|
| kind 类型标签/颜色 | `kind_registry` in 每条 YAML | 新帖子可以有全新 type，前端自动渲染 |
| 降级防线词库 | `narrative_guardrails.downgrade_*` in YAML | **无兜底**，缺配置直接报错 |
| 五环要素检测规则 | `narrative_guardrails.element_patterns` in YAML | 正则列表，缺配置直接报错 |
| 转述外壳词 | `narrative_guardrails.hearsay_markers` in YAML | 缺配置直接报错 |
| 叙事功能名称 | YAML `sentences[].role` / `hook_type` / `emotional_function` | LLM 拆解时自由命名 |
| 变量备选池 | YAML `slots[].alternatives` | 人手动维护或 LLM 生成 |
| Deconstructor prompt | `config/prompts/post_dna_deconstructor.md` | 缺失即报错，不兜底 |
| 修复 prompt | `config/prompts/post_dna_repair.md` | 校验失败回喂错误让 LLM 重写 |
| 修复轮数上限 | 环境变量 `AGENT_SOURCE_DECONSTRUCT_REPAIRS`（默认 2） | |

### 2.1.1 禁止兜底（硬规则）

**不允许任何「配置缺失时回退到代码内置默认值」的逻辑。**

配置缺失 = DNA 不合格，`validate_dna()` 必须报错并拒绝生成。
理由：兜底会让配置漂移静默发生——你以为在用 YAML 里的红线，
实际跑的是代码里那份过期的词库。宁可炸，不要悄悄降级。

当前强制项（缺任一即 `validate_dna` 失败）：

```text
narrative_guardrails.downgrade_spoilers
narrative_guardrails.downgrade_moral_closers
narrative_guardrails.downgrade_official_openers
narrative_guardrails.element_patterns
narrative_guardrails.hearsay_markers   (perspective_mode=third_party_hearsay 时)
kind_registry 覆盖 align 中出现的所有 kind
```

### 2.2 代码里允许的「最小硬编码」

只有这些是代码固有的逻辑，不算硬编码：

- 数据模型字段名（`SentenceSlot.id` 等）—— 这是 Schema
- 四道防线的**检查逻辑**（怎么查）—— 算法
- $变量解析正则（`\{\$(\w+)(?:=([^}]+))?\}`）—— 语法定义
- 短称派生算法（取最后 2 个中文字符）—— 可改为从 YAML 配置策略

---

## 3. 核心流程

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

### 3.1 拆解流程

1. 用户粘贴原始帖子文本
2. Deconstructor 从 `config/prompts/post_dna_deconstructor.md` 读 prompt，发给 LLM
3. LLM 返回结构化 DNA JSON（含 raw / align / kind_registry / guardrails）
4. 程序化验证：
   - 逐句逐词还原自检（template + span == raw，逐字相等）
   - 占位符闭环（template 的变量集合 == align 的键集合）
   - kind_registry 覆盖 align 用到的所有 kind
   - narrative_guardrails 强制项齐全
5. **校验失败 → 把错误回喂给 LLM 重写**（最多 `AGENT_SOURCE_DECONSTRUCT_REPAIRS` 轮，默认 2）
6. 仍失败 → 返回 422，前端显示错误
7. 通过后人审 → `POST /api/post_dna/save` 落盘到 `config/dna_library/{dna_id}.yaml`

### 3.1.1 数据来源链路（谁生成什么）

```text
LLM（qwen3.7-plus）        程序                   页面
─────────────────         ─────────────────      ─────────────────
role / hook_type     →     PostDNA 对象      →    渲染
emotional_function               │
raw / align / granularity        │
kind_registry / guardrails       │
template / alternatives          ▼
                          dna.to_yaml()
                                 │
                                 ▼
                     config/dna_library/*.yaml  →  页面「YAML 源码」模块
```

- **DNA 内容 100% 由 LLM 生成**（换帖子 → 换结构 → 换变量 → 换标签颜色）
- **YAML 是程序从 PostDNA 序列化出来的**（`to_yaml()`），不是手写也不是 LLM 直出
- **代码只负责**：加载配置、拼 prompt、校验、序列化、渲染

### 3.2 生成流程

1. Generator 读取 DNA YAML
2. 逐句填充槽位：覆盖值 > alternatives 随机 > 原值兜底
3. 共指传播：同一实体所有槽位同步更新，短称自动派生
4. Validator 四道防线硬校验
5. 不通过的变体自动重试（最多 3 次）

---

## 4. 数据模型核心字段

### 4.1 PostDNA（顶层）

| 字段 | 类型 | 说明 |
|---|---|---|
| `dna_id` | string | 唯一标识 |
| `topic` | string | 一句话概括 |
| `viral_drivers` | ViralDriver | 爆款引擎（好奇缺口/反差/评论钩子/节奏） |
| `engine_and_fuel` | EngineAndFuel | 发动机 + 燃料要素 + 真实感来源 |
| `narrative_guardrails` | NarrativeGuardrail | 叙事红线 + 降级词库 |
| `sentences` | SentenceSlot[] | 逐句编码 |
| `relation_graph` | RelationGraph | 三层关系图 |
| `kind_registry` | dict | 类型体系（前端动态渲染） |

### 4.2 SentenceSlot（单句）

| 字段 | 说明 |
|---|---|
| `id` | S01 ~ S0N |
| `role` | 叙事功能（悬念钩子/身份铺垫/异常信号/冲突拐点/延迟回收） |
| `hook_type` | 钩子类型 |
| `emotional_function` | 触发读者的情绪 |
| `template` | 带 `{SLOT_CODE}` 或 `{$name=value}` 的模板 |
| `slots` | slot_code → SlotValue |
| `raw` | 原帖原文（用于双向还原自检） |
| `align` | variable → {span, kind, lock}（逐词对齐） |

### 4.3 SlotValue（单槽位）

| 字段 | 说明 |
|---|---|
| `value` | 当前填充值 |
| `alternatives` | 可替换的备选值列表 |
| `constraint` | 语义约束（人读） |

---

## 5. API 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/post_dna/library` | 列出所有 DNA 模板 |
| GET | `/api/post_dna/library/{id}` | 获取完整 DNA + 对齐报告 |
| POST | `/api/post_dna/deconstruct` | 拆解帖子为 DNA |
| POST | `/api/post_dna/generate` | 批量生成变体 |
| POST | `/api/post_dna/validate` | 校验 DNA + 生成样本 |
| GET | `/api/post_dna/report/{id}` | 获取对齐报告 |

---

## 6. 四道防线（Validator）

### 防线 1：视角隔离
- 检查 `perspective_mode`：third_party_hearsay 模式下禁止第一人称
- 转述外壳词从 `narrative_guardrails` 读取

### 防线 2：要素完整度
- 身份张力 / 空间站位 / 沉默异常 / 否认断联 / 延迟回收 — 五环齐全
- 缺失任何一环 → 打回

### 防线 3：降级防线
- 降级词从 YAML 的 `downgrade_spoilers` / `downgrade_moral_closers` 读取
- 模板中出现这些词 → 打回

### 防线 4：节奏字数
- 总字数 40-300
- 单句 ≤ 60 字
- 句式长度差异 ≤ 6x

---

## 7. $变量 绑定语法

```
定义: {$name=值}     — 首次出现，定义变量并赋值
引用: {$name}         — 后续出现，复用同一变量，自动短称派生
```

同名 `$变量` 跨句出现时，解析器自动生成 `CorefEdge`，不需要手动声明 `relation_graph`。

短称派生规则：取全称最后 2 个中文字符（`米白色围巾` → `围巾`）。

---

## 8. 如何加一条新帖子的 DNA

1. 在 DNA Lab 页面粘贴帖子原文 → 点「拆解为 DNA」
2. LLM 返回结构化 JSON（含 kind_registry）
3. 人审：检查 role/hook_type/emotional_function 是否合理
4. 补充 alternatives 备选池
5. 保存为 `config/dna_library/{name}.yaml`
6. 在 DNA Lab 的「批量复刻」面板生成变体
7. 通过四道防线的变体 → 入 post_pool

---

## 9. 从 viral-video-decomposer 借鉴的设计

| 概念 | 来源 | 我们的实现 |
|---|---|---|
| narrative_function + emotional_function 双标注 | 他们的 shot table | `SentenceSlot.role` + `emotional_function` |
| 固定 hook_type 枚举 | 他们的 `viral_pattern.hook_type` | `ViralDriver.hook_type` |
| trust_signals 真实感来源 | 他们的 `viral_pattern.trust_signals` | `EngineAndFuel.trust_signals` |
| rhythm 节奏描述 | 他们的 `viral_pattern.rhythm` | `ViralDriver.rhythm` |
| kind_registry 类型体系 | 概念启发 | 每条 DNA YAML 自带，前端动态渲染 |
| originality_guardrails | 他们的核心设计 | `NarrativeGuardrail` |

---

## 10. 修改检查清单

每次修改系统，检查：

- [ ] 新配置字段是否在 YAML 中有默认值
- [ ] `to_dict()` / `from_dict()` 是否对称
- [ ] API 返回的 JSON 是否包含新字段
- [ ] 前端 TypeScript 类型是否更新
- [ ] `scripts/test_post_dna.py` 是否通过
- [ ] 降级防线词库是否从 YAML 读取（不硬编码）
- [ ] 新 kind 类型是否在 YAML 的 `kind_registry` 中声明