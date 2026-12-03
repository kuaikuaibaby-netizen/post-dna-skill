# PostDNA 完整 Schema 与字段说明

> 本文档是 [SKILL.md](../SKILL.md) 的详细参考，当 agent 需要手工产出 PostDNA JSON 或理解字段约束时使用。

---

## 1. 三层体系

```
PostDNA
├── Layer 1: 全局元数据
│   ├── dna_id / topic / original_text
│   ├── viral_drivers        (爆款抓人三要素)
│   ├── engine_and_fuel       (发动机 + 燃料 + 真实感)
│   └── narrative_guardrails  (叙事红线 + 降级词库)
├── Layer 2: 句-词编码
│   └── sentences[]           (每句一个 SentenceSlot)
└── Layer 3: 关系图谱
    └── relation_graph        (共指边 / 递进边 / 呼应边)
```

---

## 2. 顶层 PostDNA 字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `dna_id` | string | Y | 英文 slug，如 `scarf_regret_v1` |
| `original_text` | string | N | 原始帖子全文（程序填充） |
| `topic` | string | Y | 一句话概括故事 |
| `viral_drivers` | ViralDriver | Y | 爆款引擎 |
| `engine_and_fuel` | EngineAndFuel | Y | 发动机 |
| `narrative_guardrails` | NarrativeGuardrail | Y | 红线（7 项全填，缺一作废） |
| `sentences` | SentenceSlot[] | Y | 3-8 句 |
| `relation_graph` | RelationGraph | Y | 三层关系 |
| `kind_registry` | dict | Y | align 中所有 kind 必须在此声明 |

---

## 3. ViralDriver（爆款引擎）

```json
{
  "hook_type": "认知上限发问 | 反常识 | 痛点反问 | 结果先行 | 冲突悬念 | 情绪共鸣 | 视觉奇观 | 身份代入 | 数字冲击 | 伦理错位",
  "ambiguity_gap": "哪里留白、让读者必须自己猜",
  "shock_contrast": "哪里制造反差与震惊",
  "comment_trigger": "为什么读者会想评论",
  "rhythm": "递进悬念式 | 三段式 | 反转式 | 日常流 | 快切 | 层层加码"
}
```

---

## 4. EngineAndFuel（发动机）

```json
{
  "engine": "核心驱动力一句话",
  "fuel_factors": [
    {
      "factor_name": "要素名（如 身份与关系 / 空间与站位 / 沉默与否认 / 信物与延迟回收）",
      "concrete_value": "帖子里这个要素的具体值",
      "implied_meaning": "这个值在读者脑中推导出什么",
      "replace_risk": "换成别的会损失什么（传播降级说明）"
    }
  ],
  "trust_signals": ["真实感来源，如 转述外壳 / 具体细节 / 日常场景 / 身份背书"]
}
```

---

## 5. NarrativeGuardrail（叙事红线）⚠️ 最容易踩坑

**7 个字段必须全部填写，留空数组直接作废。程序不做兜底。**

```json
{
  "perspective_mode": "third_party_hearsay | first_person | direct_narration",

  "no_spoilers": true,
  "style": "克制、简短、留白、不替读者下定论",

  "downgrade_spoilers": [
    "把本条帖子的悬念写死、说破答案时会出现的词（至少 4 条，针对本条帖子定制）"
  ],

  "downgrade_moral_closers": [
    "替读者下定论/升华说教的结尾短语（至少 3 条）"
  ],

  "downgrade_official_openers": [
    "会让帖子变成通稿的官方腔开头（至少 3 条）"
  ],

  "hearsay_markers": [
    "仅当 perspective_mode=third_party_hearsay 时填写；必须覆盖转述者变量的所有 alternatives"
  ],

  "element_patterns": {
    "要素名": {
      "slots": ["S04.STMT_DENY", "S04.STMT_COLOR"],
      "patterns": ["(不是|不认识|认错|搞错|没看见|不喜欢|不戴|丢了)"]
    }
  }
}
```

### 5.1 element_patterns 关键规则

- **优先使用槽位绑定形态**（`slots` + `patterns`），只检查指定槽位的取值。
- `patterns` 要覆盖该槽位 **所有 alternatives** 的可能取值；太窄会导致备选值替换后报错。
- 如果 `patterns` 不好概括，可以只写 `slots`（表示该槽位有值即算具备）。
- 五要素通常需要：身份张力、空间站位、沉默异常、否认行为、延迟回收。

### 5.2 备选池自洽（核心理念）

程序会逐项检查：每个 `alternatives` 值替换后是否仍通过全部门禁。任一备选值不通 = DNA 作废。

因此写 `narrative_guardrails` 时必须覆盖「所有可能的替换结果」：
- `hearsay_markers` 列出转述者变量的 **所有** alternatives
- `element_patterns` 的正则覆盖对应槽位的 **所有** alternatives

---

## 6. SentenceSlot（单句编码）

```json
{
  "id": "S01",
  "role": "叙事功能：悬念钩子 | 身份空间铺垫 | 异常信号埋点 | 冲突拐点与断联 | 延迟回收留白收束 | 层层加码 | 反转揭示",
  "hook_type": "这一句的钩子手法",
  "emotional_function": "触发读者的情绪（自我投射/道德警觉/遗憾感/困惑震惊/荒诞好笑/怅然余味…）",
  "raw": "原帖该句原文，一字不差（含标点）",
  "template": "用 {VAR_NAME} 占位符写出的模板",
  "slots": {
    "VAR_NAME": {
      "value": "该变量在原文中的实际值",
      "alternatives": ["同张力等级的备选1", "备选2", "备选3"],
      "constraint": "语义约束说明"
    }
  },
  "align": {
    "VAR_NAME": {
      "span": "该变量对应 raw 中的原文切片（一字不差）",
      "kind": "变量类型，必须在 kind_registry 中声明",
      "lock": "这个变量为什么不能随便换",
      "granularity": "词 | 词组 | 短语 | 句子",
      "info_gain": "这个变量给读者新增了什么信息；若只是承接前文则写 无新增信息，仅承接"
    }
  },
  "echo_targets": ["S05"]
}
```

### 6.1 硬约束

1. **raw 必须是原帖原文，一字不差**。
2. **template 中每个 `{VAR}` 替换为 align 中对应 span 后，必须逐字等于 raw**（程序校验，不通过作废）。
3. **align 必须覆盖 raw 的每一个字**：变量切片之外的文字是固定模板文字。
4. **每个承载独立语义的词或词组都要单独成变量**，不要把两件事塞进一个变量。
5. 纯连接词、标点、语气助词可以留在 template 里做固定文字。

### 6.2 变量拆分粒度示例

```
❌ 差：「说不是她的、自己从不戴这种颜色」→ 一个变量
✅ 好：
   STMT_DENY（说不是她的）— 否认归属
   STMT_COLOR（自己从不戴这种颜色）— 用偏好佐证
```

---

## 7. RelationGraph（关系图谱）

```json
{
  "coref_edges": [
    {
      "entity_name": "信物-围巾",
      "slot_paths": ["S03.PROP_FULL", "S04.PROP_REF", "S05.PROP_REF"],
      "shorten_from": "S03.PROP_FULL"
    }
  ],
  "progression_edges": [
    {
      "from_sentence": "S01",
      "to_sentence": "S02",
      "function": "钩子发问 → 身份与空间铺垫"
    }
  ],
  "echo_edges": [
    {
      "source_sentence": "S03",
      "target_sentence": "S05",
      "echo_slot": "PROP_REF",
      "description": "落下的围巾在多年后搬家时翻出，信物穿越时间完成回收"
    }
  ]
}
```

### 7.1 共指规则

- 同一实体首次出现用全称变量（如 `PROP_FULL` = 米白色围巾），后续用简称变量（如 `PROP_REF` = 围巾）。
- 二者必须在 `coref_edges` 中声明，`shorten_from` 指向全称槽位路径。
- 全称→短称的派生规则：取全称最后 2 个中文字符（程序自动执行）。

---

## 8. kind_registry（类型体系）

**align 中每个 kind 都必须在此声明。** 颜色只能从调色板中选择。

调色板（tailwind class 组合）：
```
bg-rose-500/20 text-rose-300 border-rose-500/30
bg-violet-500/20 text-violet-300 border-violet-500/30
bg-sky-500/20 text-sky-300 border-sky-500/30
bg-amber-500/20 text-amber-300 border-amber-500/30
bg-pink-500/20 text-pink-300 border-pink-500/30
bg-cyan-500/20 text-cyan-300 border-cyan-500/30
bg-teal-500/20 text-teal-300 border-teal-500/30
bg-slate-500/20 text-slate-300 border-slate-500/30
bg-blue-500/20 text-blue-300 border-blue-500/30
bg-emerald-500/20 text-emerald-300 border-emerald-500/30
bg-orange-500/20 text-orange-300 border-orange-500/30
bg-red-500/20 text-red-300 border-red-500/30
bg-indigo-500/20 text-indigo-300 border-indigo-500/30
bg-purple-500/20 text-purple-300 border-purple-500/30
bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/30
bg-lime-500/20 text-lime-300 border-lime-500/30
```

示例：
```json
{
  "entity": {
    "label": "名词·主体",
    "color": "bg-rose-500/20 text-rose-300 border-rose-500/30"
  },
  "narrator_shield": {
    "label": "名词·转述者",
    "color": "bg-amber-500/20 text-amber-300 border-amber-500/30"
  },
  "denial": {
    "label": "动词·否认",
    "color": "bg-red-500/20 text-red-300 border-red-500/30"
  }
}
```

---

## 9. 自检清单（输出前逐条过）

1. 每句 raw 是否与原文一字不差？
2. 每句 template 用 align.span 替换后是否逐字等于 raw？
3. align 里的 kind 是否都在 kind_registry 里？
4. narrative_guardrails 的 7 个字段是否都填了？
5. 有没有把两个独立语义塞进同一个变量？
6. **把每个 alternatives 值代入模板后，还过得了 element_patterns 和 hearsay_markers 吗？**
7. **hearsay_markers 是否覆盖了 SOURCE 类变量的所有备选值？**

---

## 10. 四道防线（Validator 校验逻辑）

执行 `dna.py validate` 或 `dna.py save` 时，程序运行以下防线：

| 防线 | 检查内容 | 数据来源 |
|---|---|---|
| 1. 视角隔离 | third_party_hearsay 禁止第一人称；必须含转述外壳词 | `perspective_mode` + `hearsay_markers` |
| 2. 要素完整度 | 五环（身份/空间/沉默/否认/延迟回收）齐全 | `element_patterns` |
| 3. 降级防线 | 文本不含写死悬念/说教结尾/官方腔开头 | `downgrade_spoilers/moral_closers/official_openers` |
| 4. 节奏字数 | 总字数 40-300，单句 ≤60，句式长度差异 ≤6x | 硬编码算法 |