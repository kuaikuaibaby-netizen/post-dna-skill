# IR 流水线 SOP — 四步隔离改编（v1 封版）

> 目标：任意给一篇新爆款帖 → 跨题材改编出高水准新帖，全程锁死注意力分散与幻觉。
> 前提：**无需 API Key**。本 SOP 面向手工/多窗口操作，所有校验由本地 CLI 完成。

---

## 0. 三道门禁的职责边界

这是整套流程的设计基石。三层互不越界，各管一段：

| 门禁层 | 真正擅长的事 | 明确的盲区（交给别层） |
|---|---|---|
| **代码硬门禁（CLI）** | 原文锚定、动态节奏、AI 腔、n-gram 查重 | 语义质感、逻辑常识 |
| **Step 2 蓝图自检** | 跨领域物理/制度耗时、证据链闭环 | 最终成文的文学网感 |
| **Step 4 独立盲测** | 潜台词命中、留白效果、滑屏留存、分镜腔 | 专业流程耗时、隐蔽逻辑漏洞 |

**关键教训**：盲测的盲区是「跨领域专业知识」。普通读者不知道政务 App 的响应时间，所以时间线硬伤不会被盲测发现——必须在 Step 2 由人做常识自检。

---

## 1. 文件流

```
原帖文本
   │
   ├─ Step 1 ──→ tests/ir_<topic>.json          【CLI: validate-ir】
   │               (NarrativeIR)
   │
   ├─ Step 2 ──→ tests/blueprint_<topic>.json   （人工常识自检）
   │               (AdaptationBlueprint)
   │
   ├─ Step 3 ──→ tests/draft_<topic>.txt        【CLI: validate-draft】
   │               (纯文本草稿)
   │
   └─ Step 4 ──→ 零历史窗口盲测                  （人工判读 4 问）
```

---

## 2. 逐步操作

### Step 0｜体裁路由（先分流，再拆解）

**喂什么**：原帖全文 + `config/prompts/ir/step0_route_genre.md`

**产出**：`{"genre": "...", "reason": "...", "confidence": "high|medium|low"}`

**五个体裁**（定义在 `config/genres.yaml`，加体裁不用改代码）：

| genre | 核心字段 | 适用 |
|---|---|---|
| `narrative_reversal` | setup / info_gap / trigger / reversal / residue | 冲突反转帖 |
| `deep_dive` | hook / contrast / turning_points / landing | 人物事件拆解 |
| `howto_checklist` | pain_scene / counter_intuitive / steps / risks | 干货避坑 |
| `opinion_hot_take` | target / angle / arguments / punchline | 观点评论 |
| `unclassified` | 无 | 不合任何原型 → 转人工 |

**关键**：`unclassified` 是合法输出。硬套模板产出的假结构，比不拆更有害。

```bash
python scripts/dna.py genres          # 查看体裁表
python scripts/dna.py prompt step0    # 输出路由 prompt
```

---



### Step 1｜纯拆解（拆解 IR）

**喂什么**
- Prompt：`config/prompts/ir/step1_deconstruct_ir.md`
- 输入：原帖全文

**禁传什么**
- 无（此步只需原帖本身）

**产出**：`tests/ir_<topic>.json`

**铁律**
- `original_text` **必须由程序从源文件原样注入**，严禁手抄——手抄必然改字。
- 每个 `exact_quote` 必须是原文精确连续子串。
- `surface_fact` 严禁脑补原文没写的信息（原文写「舞蹈老师」就不能写「年轻的舞蹈老师」）。

**跑校验**
```bash
python scripts/dna.py validate-ir tests/ir_<topic>.json
```
必须 `"ok": true`。三类报错会精准定位：

| 报错 | 含义 | 修法 |
|---|---|---|
| 疑似改字（含相似度与差异位置） | 抄原文时改了一个字 | 改回原文 |
| 疑似跳字（含漏掉的具体字符） | 拼接时漏了字 | 补上或重抄 |
| **槽位 source_quote 不是原文子串** | **幻觉：原帖没写却编出来了** | **删掉该槽位，写进 `null_slots`** |
| 缺少核心槽位 | 该体裁 required 未填 | 填上，或显式声明 `null_slots` |

**`null_slots` 是防幻觉的关键**：必填校验会逼模型编造不存在的要素。原帖确实没有的，显式声明 null，不要硬凑。

---

### Step 2｜纯逻辑映射（出蓝图）

**喂什么**
- Prompt：`config/prompts/ir/step2_map_blueprint.md`
- 输入：Step 1 产出的 IR JSON

**禁传什么**
- 不要在此步写任何正文句子。**严禁**让模型「顺手写一段」。

**产出**：`tests/blueprint_<topic>.json`

**逐拍映射要求**
- 源 IR 每一拍 → 蓝图每一拍，`keep_implicit` 标记必须继承。
- 每个 state 实体 → 新题材等效实体，因果链同构。
- 每项必须附 `feasibility_check`。

**人工常识自检（不可跳过）**

1. **跨领域时间线**：原帖的反转耗时在新领域成立吗？
   - 反例：原帖「下午投诉→晚上退款」（税务/住建可当天），照搬到「政务 App 劳动监察」就不成立（需 3–5 工作日）。
   - 解法：改时间跨度（第三天下午），或补**当事人当天可感知的即时触发动作**（受理回执发公司群、抄送关键人、收到短信通知）。

2. **证据链闭环**：前拍的口头套话/留痕，后拍有没有进入证据包？
   - 反例：当面口头承认「加班费按基本工资算」，但没有录音，后拍材料里也没这项。
   - 解法：把口头套话改为**文字留痕**（微信文字问 + 对方语音转文字回），证据自动进手机。

---

### Step 3｜纯节拍起草（出草稿）

**喂什么**
- Prompt：`config/prompts/ir/step3_draft_from_blueprint.md`
- 输入：**只有**蓝图 JSON + 源 IR 的 `StyleFingerprint`
- **不给**原帖 `original_text`、不给 Step 1 的 beat_sheet 原文锚点

**禁传什么**
- 严禁把原帖全文塞进这一步——否则模型被原帖具体词句锚定，写出僵硬的换皮文。
- **物理隔离是硬要求，不是建议**。若在同一会话里边看原帖边写，模型会直接做查找替换，产出「换词洗稿」。判定信号：成稿出现任意 ≥12 汉字与原帖逐字一致（`validate-draft` 会以 error 拦截）。
- 有子 Agent 时：起一个**干净子上下文**，只投喂 `blueprint.json` + `StyleFingerprint`。
- 无子 Agent 时：**先新开一个会话窗口**再写，物理上杜绝看到原帖。不要依赖「我保证不看」这类自觉。

**产出**：`tests/draft_<topic>.txt`

**质感约束（写作时逐条对照）**
1. 严禁精确秒数计时（「愣了两秒」「悬了两秒」）= 分镜腔
2. 用具体动作承载情绪，不直接写情绪
3. 对话不解释，不加「意思是……」
4. 细节只写推动叙事的，不堆砌
5. **首句防滑走**：控制在 60–70 字内，核心反差前置，别把钩子埋在句尾
6. **短对话独立分行**：一问一答各占一行，带引号，不揉成无引号长段

**跑校验**
```bash
python scripts/dna.py validate-draft tests/draft_<topic>.txt --ir tests/ir_<topic>.json
```

必须 `"ok": true`。error 必须修到通过再交货：

| error 类型 | 含义 | 处理 |
|---|---|---|
| 平均句长 > 1.8x | 节奏严重失焦，AI 流水账 | 拆句 / 删冗余细节 |
| 最长句 > 1.8x | 单句信息过载 | 拆分该句 |
| AI 腔命中 | 出现「综上所述」「这大概就是」等 | 删除该句 |
| 视角禁词 | 人称模式与禁词冲突 | 统一视角 |
| **3-gram 重合 > 35%** | **整体换词洗稿** | **整篇重写，先检查 Step 3 是否偷看了原帖** |
| **连续 ≥12 汉字一致** | **整句照抄** | **重写命中片段，检查 Step 2 场景道具清零** |

### 防洗稿门禁的校准依据

10 篇跨领域正常改编实测：Jaccard 重合率 0.6%–6.0%，最长连续相同 3–12 字。
阈值设定：`>25% warn / >35% error`，`≥10 字 warn / ≥12 字 error`。
**正常改编的重合率应该是个位数**——如果一道题跑出 50%+，那不是改编，是洗稿。

warning 可放行，但连续多轮 warning 说明题材需要铺陈，属正常。

---

### Step 4｜独立盲测（零历史窗口）

**喂什么**
- Prompt：`config/prompts/ir/step4_blind_reader_test.md`
- 输入：`draft_<topic>.txt` 纯文本

**禁传什么**
- **绝对不能**在原窗口跑——原窗口已有原帖、蓝图、改编全过程，已污染。
- **必须新开空白对话窗口**，只贴 Prompt + 草稿纯文本。

**判读 4 个回答**

| 问题 | 怎么用 |
|---|---|
| 1. 因果复述 | 与蓝图逐拍对齐 → 检查逻辑穿帮 |
| 2. 潜台词 | 是否命中蓝图 `keep_implicit: true` 的推导 → 检查留白是否生效 |
| 3. 挑刺 | 是否点名啰嗦/分镜腔/说教 → 检查质感 |
| 4. 互动意愿 | 8 分以上可用；看划走风险点在哪一句 |

**终审判定**
- 潜台词命中率：`keep_implicit: true` 的拍是否都被读出？
- 逻辑穿帮：复述有无偏差？
- 句长实感：盲测若点名「太长读不完」，说明门禁阈值需收紧。

---

## 3. 已有夹具（回归用）

| 文件 | 说明 |
|---|---|
| `tests/fixture_scarf.json` | 围巾帖（越界暗示，第三人称转述） |
| `tests/fixture_power.json` | 职场周会反杀（权力反转，第一人称） |
| `tests/fixture_cobbler.json` | 修鞋大爷退钱（身份错位） |
| `tests/fixture_ledger.json` | 补课费账本（延迟顿悟） |
| `tests/ir_rent_deposit.json` | 租房退押金反杀（权力反转，CRUD 双轮对话） |
| `tests/fixture_negative_char_sub.json` | 负向：改字 |
| `tests/fixture_negative_word_skip.json` | 负向：跳字拼接 |

**全量回归**
```bash
python tests/test_ir_validator.py
python scripts/test_post_dna.py
```

---

## 4. 阈值配置位置

所有阈值在 `config/gate_rules.yaml`，代码零硬编码：

```yaml
rhythm:
  adapted:
    avg_ratio_warn: 1.5        # 平均句长超过源帖 1.5 倍 → warning
    avg_ratio_error: 1.8       # 超过 1.8 倍 → error 硬拦截
    sentence_count_warn: 0.3   # 句数偏离
    max_line_ratio_warn: 1.5
    max_line_ratio_error: 1.8

universal_ai_cliches: [...]     # AI 腔黑名单
perspective:
  taboos:
    first_person: [...]         # 第一人称禁转述外壳词
    third_party_hearsay: [...]  # 转述禁第一人称
```

---

## 5. 已知边界

| 问题 | 由谁兜 |
|---|---|
| 跨政府/机构流程的真实耗时 | Step 2 人工常识自检 |
| 证据链是否闭环 | Step 2 人工常识自检 |
| 文学质感、分镜腔、说教腔 | CLI + Step 4 盲测 |
| 隐蔽逻辑漏洞 | Step 2 自检（盲测不可靠） |
| 时间线现实性 | Step 2 自检（盲测是盲区） |

**记住：盲测不是万能的。它测不出读者不知道的事。**
---

## 6. System-1 候选排序（实验性工具，**非流程必需**）

> ⚠️ **这一节不属于流水线。**
> 四步 SOP（Step 0–4）不依赖 System-1，`validate-ir` / `validate-draft` 也完全不碰它。
> Laya 服务挂了，整个流程照常运行。这是一条独立命令，用不用都不影响主线。

**它解决什么问题**：只有当你**一次生成了多版草稿**、需要挑出最好的那一版送盲审时才有意义。
当前 SOP 走的是单线流程（一版一版改），没有候选池，就不需要它。

**它解决不了什么**：不能替代 Step 4 盲审（给分数不给句子位置）、不能做确定性校验、
不能拆解或改编。

**位置**（如果要用）：Step 3 起草之后、Step 4 盲审之前。

```bash
python scripts/dna.py rank-drafts \
  draft_v1.txt draft_v2.txt draft_v3.txt
```

**只做相对排序，不做绝对判定**——这一点必须坚持，原因见下表。

### 实测：为什么用 typed-score 模型而不是生成式模型

| 模型 | v1（被否） | v2（被否） | v3（通过） | 排序 | 离散度 |
|---|---|---|---|---|---|
| Laya 421M（typed score 头） | 15.3 | 17.2 | **18.7** | ✅ 正确 | **3.40** |
| Qwen2.5-7B（单分数） | 8.0 | 8.0 | 8.0 | ❌ | 0.00 |
| Qwen2.5-7B（分 4 维问） | 18 | 18 | 18 | ❌ | 0 |

**生成式模型被要求打分时会回归众数。** 这不是 prompt 问题，是解码机制问题——它输出的是采样的 token，不是分布。typed score 头能给出整个量表上的分布，所以能分辨。

### 绝对分为什么不能用

Laya 在 S1Bench（第三方基准，6 子集 ×1999 条）上只有 0.625，ECE 0.130（校准差）。
实测我们自己的围巾真爆款在它这里只有 15.8/40，远低于它默认的 pass 阈值 24。
**拿绝对分判生死会误杀真爆款。只用相对顺序。**

### 离散度守卫

`rank-drafts` 会检查本批样本的分数离散度。低于 `system1.yaml` 的 `min_spread`（默认 0.5）
时标记 `degenerate: true` 并返回非零退出码——**分不动的时候，不要相信那个排序**。

### 换模型

改 `config/system1.yaml` 的 `active` + 加一段 `backends` 即可，代码不动。
已预留 Kev-4B / Kev-9B / Clef-flash 的接入位（`/v1/systemone` 协议）。

### 什么时候干脆别用它

1. **只有一版草稿** —— 没有比较对象，排序无意义。
2. **需要知道「哪里不好」** —— 它给分数不给位置。让 LLM 做配对比较（直接读 A、B 两篇说哪个更好、差在哪）比打分可靠得多。
3. **需要绝对质量判定** —— 它的绝对分不可信（S1Bench 0.625、ECE 0.130；围巾真爆款在它这里只有 15.8/40）。

**经验法则**：生成式模型打分不行，但判断行。多个候选之间选优，直接让 LLM 读两篇做配对比较，
比任何小模型的绝对打分都可靠。System-1 的价值只在于「快」和「便宜」，不在于「准」。
