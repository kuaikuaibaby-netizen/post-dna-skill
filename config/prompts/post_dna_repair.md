上一次拆解的结果没有通过程序校验。请修正后**重新输出完整 JSON**（不要只输出差异部分，不要解释，不要 markdown 围栏）。

## 校验报出的问题

{{ERRORS}}

## 上一次的输出

```json
{{JSON}}
```

## 修正要求

1. 如果是 `raw` / `align` 还原不一致：检查 template 里每个 `{VAR}` 是否都能在 align 中找到对应 span，且把这些 span 按顺序替换回 template 后必须与 `raw` 逐字相等（标点也要一致）。
2. 如果是 `kind_registry` 未覆盖：把 align 里出现的每个 kind 都在 kind_registry 中补上 `label` 和 `color`。
3. 如果提示 `narrative_guardrails` 缺项：把缺失字段补齐，**不允许留空数组**（除非规则明确允许空）。
4. 如果是「某备选值替换后要素缺失」或「未检测到转述外壳」：
   - 说明 `narrative_guardrails.element_patterns` / `hearsay_markers` 覆盖得太窄，只匹配了原文。
   - 修法是**放宽正则**，让它能命中该变量的**所有** alternatives，而不是删掉备选值。
   - 例：要素「信物」→ `"(围巾|手套|丝巾|发卡|项链|帽子)"`；要素「否认行为」→ `"(不是|不认识|认错|没看见|不喜欢|讨厌|不戴)"`；`hearsay_markers` 要列出所有转述者备选值。
5. 如果 `perspective_mode` 与 `hearsay_markers` 不匹配：要么
   - 原文确实有「朋友说/同事说」等转述外壳 → 填上实际出现的词；或
   - 原文没有转述外壳 → 把 `perspective_mode` 改成 `direct_narration`（或原文是第一人称则用 `first_person`）。
6. 不要为了过校验而删掉句子、合并变量或清空 alternatives；保持原有结构和粒度判断。

输出要求与第一次完全一致：只输出一个 JSON 对象。