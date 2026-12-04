"""
post_dna.validator — IR 校验与改编门禁

三层职责：
  1. validate_ir()          拆解侧：Schema 合法性 + 原文逐字锚定
  2. validate_adapted_post() 改编侧：只守 3 条红线 + 结构完整性
  3. 网感/节奏/可读性 → 交给 Step 4 独立盲审，不进代码

代码只做确定性判断，不做审美判断。
所有阈值与正则从 config/gate_rules.yaml 读取，代码零硬编码。

旧版四道防线（视角/要素/降级/节奏）已随 PostDNA 一并下线。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import yaml


def _load_gate_rules() -> dict:
    """从 config/gate_rules.yaml 加载门禁配置，缺失则报错"""
    from post_dna.paths import CONFIG_DIR
    path = CONFIG_DIR / "gate_rules.yaml"
    if not path.exists():
        raise FileNotFoundError(f"缺少门禁配置: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


_GATE = _load_gate_rules()


def _pattern(name: str) -> "re.Pattern":
    """从 gate_rules.yaml 的 patterns 节取正则并编译。
    配置缺失直接报错，不做代码兜底——兜底会让配置漂移静默发生。"""
    pats = _GATE.get("patterns", {})
    if name not in pats:
        raise KeyError(
            f"gate_rules.yaml 缺少 patterns.{name} —— 正则必须外置，不在代码里写死"
        )
    return re.compile(pats[name])




# ═══════════════════════════════════════════════════════════════════════════════
# 通用 IR 校验器 — 阶段 B（零 engine_type 分支 / 所有词表从 gate_rules.yaml 读取）
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ValidationResult:
    passed: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.passed and len(self.errors) == 0

    def add_error(self, msg: str):
        self.errors.append(msg)
        self.passed = False

    def add_warning(self, msg: str):
        self.warnings.append(msg)

    def summary(self) -> str:
        lines = []
        status = "✅ 通过" if self else "❌ 不通过"
        lines.append(f"校验结果: {status}")
        if self.errors:
            lines.append(f"  错误 ({len(self.errors)}):")
            for e in self.errors:
                lines.append(f"    - {e}")
        if self.warnings:
            lines.append(f"  警告 ({len(self.warnings)}):")
            for w in self.warnings:
                lines.append(f"    - {w}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# IR 校验器
# ═══════════════════════════════════════════════════════════════════════════════

class IRValidator:
    """通用 IR 校验器：跨题材确定性硬门禁，零 engine_type 分支。
    所有词表从 gate_rules.yaml 读取。"""

    def validate(self, ir) -> ValidationResult:
        """对 NarrativeIR 执行完整校验"""
        r = ValidationResult()

        # ── 1. Schema 合法性 ──
        self._check_schema(ir, r)
        if r.errors:
            return r

        # ── 2. Beat Sheet 游标递增子串命中 ──
        self._check_beat_grounding(ir, r)

        # ── 3. State Graph 逐条证据精确子串命中 ──
        self._check_state_evidence(ir, r)

        # ── 4. 文风统计自动计算 ──
        self._check_style_computed(ir, r)

        # ── 5. 体裁 Schema（多态，按 genres.yaml 分派） ──
        self._check_genre_schema(ir, r)

        # ── 6. 通用硬门禁（视角禁词、节奏、AI 腔） ──
        self._check_universal_gates(ir, r)

        return r

    # ── 体裁 Schema 校验（多态） ──

    def _check_genre_schema(self, ir, r: ValidationResult):
        """按体裁校验核心槽位，并逐字锚定每个槽位的 source_quote。

        三条规则：
          1. genre 必须是 genres.yaml 里声明过的（unclassified 是合法兜底）
          2. 该体裁的 required 槽位，要么在 genre_slots 里，要么在 null_slots 里显式声明缺失
             —— 「允许 null」是防幻觉的关键：必填校验会逼模型编造不存在的要素
          3. 每个 slot 的 source_quote 必须是 original_text 的逐字子串
        """
        from post_dna.models import load_genres

        genres = load_genres()
        genre = getattr(ir, "genre", "") or ""

        if not genre:
            r.add_warning(
                "未声明体裁（genre 为空）——建议先跑 Step 0 路由，"
                "不同体裁的核心字段完全不同"
            )
            return

        if genre not in genres:
            r.add_error(
                f"未知体裁「{genre}」——必须是 {list(genres)} 之一"
            )
            return

        spec = genres[genre]

        # unclassified：不套模板，转人工
        if genre == "unclassified":
            r.add_warning(
                "体裁标记为 unclassified —— 该帖不符合任何已知原型，"
                "已跳过结构校验，建议转人工拆解，不要硬套模板"
            )
            return

        required = spec.get("required") or []
        slots = {x.key: x for x in getattr(ir, "genre_slots", []) if x.key}
        nulls = set(getattr(ir, "null_slots", []) or [])

        # ── 完整性 + null 合法化 ──
        missing = []
        for key in required:
            if key not in slots and key not in nulls:
                missing.append(key)
        if missing:
            r.add_error(
                f"体裁「{spec.get('label', genre)}」缺少核心槽位：{'/'.join(missing)}。"
                f"原帖确实没有的，请写入 null_slots 显式声明，不要留空也不要编造"
            )

        # ── 槽位名合法性 ──
        allowed = set(required) | set(spec.get("optional") or [])
        unknown = [k for k in slots if k not in allowed]
        if unknown:
            r.add_warning(
                f"体裁「{genre}」出现未定义的槽位：{'/'.join(unknown)}——"
                f"该体裁允许的是 {sorted(allowed)}"
            )

        # ── 逐字锚定 ──
        text = getattr(ir, "original_text", "") or ""
        for key, slot in slots.items():
            content = (slot.content or "").strip()
            quote = (slot.source_quote or "").strip()

            if not content:
                r.add_error(f"槽位 {key} 的 content 为空")
                continue
            if not quote:
                r.add_error(
                    f"槽位 {key} 缺少 source_quote——每提取一个要素都必须能指回原文，"
                    f"否则视为脑补"
                )
                continue
            if text and quote not in text:
                r.add_error(
                    f"槽位 {key} 的 source_quote「{quote[:30]}」不是原文逐字子串——"
                    f"疑似幻觉：原帖没写却编出来了"
                )

    def validate_adapted_post(self, draft_text: str, source_ir, blueprint=None) -> ValidationResult:
        """改编稿校验 —— 代码只守 3 条红线，网感交给 Step 4 盲审。

        红线 1 防洗稿：字面重合、连续照抄、同义词换场景
        红线 2 硬锚点：粒子落地、角色锚定、视角声明、蓝图完整性
        红线 3 机器味：AI 腔 / 说教词黑名单

        降级为 warning（不进 error，不打回）：
          节奏句长 —— 属于网感判断，代码只能提醒，最终由盲审判定
          引号标点 —— 手工可补，不值得阻塞流水线
        """
        r = ValidationResult()

        # ══ 红线 1：防洗稿 ══
        self._check_ngram_dedup(draft_text, source_ir.original_text, r)
        self._check_surface_motifs(draft_text, source_ir, r)

        # ══ 红线 2：硬锚点完整度 ══
        self._check_perspective_taboos(draft_text, source_ir.style.perspective, r)
        if blueprint is not None:
            self._check_entity_anchors(draft_text, blueprint, r)
            self._check_particle_graph(draft_text, source_ir, blueprint, r)

        # ══ 红线 3：机器味黑名单 ══
        self._check_ai_cliches(draft_text, r)

        # ══ 仅提示（不打回）══
        self._check_rhythm_advisory(draft_text, source_ir, r)
        self._check_quotation_marks(draft_text, r)

        return r

    # ── 粒子图编译硬校验 ──

    def _check_particle_graph(self, draft_text: str, source_ir, blueprint, r: ValidationResult):
        """原子功能粒子图编译校验：源 IR 的 particles/relations 在新题材中是否
        逐 ID 等价。

        四道硬约束，缺任一直接 error：
          1. 完整性：mapped_particles 必须覆盖源 particles 的每一颗
          2. 关系覆盖：mapped_relations 必须覆盖源 relations 的每一条边
          3. 表层销毁：新粒子的 surface_value 严禁命中原帖的 surface_motifs
          4. 降级检查：disposition 为非 exact 的粒子必须给出原因
        """
        src_particles = getattr(source_ir, "particles", [])
        src_relations = getattr(source_ir, "relations", [])
        if not src_particles:
            return  # 源侧无粒子表（旧 IR），不参与编译检查

        mp = getattr(blueprint, "mapped_particles", []) or []
        mr = getattr(blueprint, "mapped_relations", []) or []
        motifs = getattr(source_ir, "surface_motifs", []) or []

        mp_by_id = {x.source_id: x for x in mp}
        mr_set = {(x.source_id, x.target_id) for x in mr}

        # ── 1. 完整性 ──
        missing_p = [p.id for p in src_particles if p.id not in mp_by_id]
        if missing_p:
            r.add_error(
                f"粒子图不完整：源 IR 的 {len(src_particles)} 颗粒子中，"
                f"有 {len(missing_p)} 颗未映射（{'/'.join(missing_p)}）——"
                f"缺一颗粒子即判失败"
            )

        # ── 2. 关系覆盖 ──
        missing_r = [f"{x.source_id}→{x.target_id}" for x in src_relations
                     if (x.source_id, x.target_id) not in mr_set]
        if missing_r:
            r.add_error(
                f"粒子关系不完整：源 IR 的 {len(src_relations)} 条边中，"
                f"有 {len(missing_r)} 条未覆盖（{'/'.join(missing_r)}）——"
                f"断一条边即判失败"
            )

        # ── 3. 表层销毁 ──
        for p in src_particles:
            mp_entry = mp_by_id.get(p.id)
            if not mp_entry:
                continue
            nsv = getattr(mp_entry, "new_surface_value", "") or ""
            hit = [m for m in motifs if m and m in nsv]
            if hit:
                r.add_error(
                    f"粒子 {p.id} 表层洗稿：新载体「{nsv[:40]}」命中"
                    f"原帖表面母题（{'/'.join(hit)}）。必须整体重构物理世界，"
                    f"而不是换近义词"
                )

        # ── 4. 降级检查 ──
        for p in src_particles:
            mp_entry = mp_by_id.get(p.id)
            if not mp_entry:
                continue
            disp = getattr(mp_entry, "disposition", "exact") or "exact"
            if disp != "exact" and not getattr(mp_entry, "invariant_check", ""):
                r.add_warning(
                    f"粒子 {p.id} 标记为 {disp}，但未填写 invariant_check 说明原因"
                )

        # ── 5. 落地检查：粒子必须真的写进正文 ──
        self._check_particle_landing(draft_text, src_particles, mp_by_id, r)

    def _check_particle_landing(self, draft_text: str, src_particles,
                                mp_by_id: dict, r: ValidationResult):
        """校验每颗粒子的 anchor_tokens 是否出现在成稿正文里。

        蓝图声明「7 颗粒子都映射了」不等于成稿真的写了这 7 颗——
        设计蓝图时想得很好、起草时漏掉一环，是这条流水线最常见的失手。
        anchor_tokens 是确定性锚点，1-3 个具体词，命中即算落地。
        """
        for p in src_particles:
            mp_entry = mp_by_id.get(p.id)
            if not mp_entry:
                continue
            tokens = [t for t in (getattr(mp_entry, "anchor_tokens", None) or []) if t]
            if not tokens:
                r.add_warning(
                    f"粒子 {p.id}（{p.functional_role}）未提供 anchor_tokens——"
                    f"无法验证它是否真的写进了正文，建议每个粒子给 1-3 个落地锚点词"
                )
                continue

            missing = [t for t in tokens if t not in draft_text]
            if missing:
                r.add_error(
                    f"粒子未落地：{p.id}（{p.functional_role}）的锚点"
                    f"「{'/'.join(missing)}」未出现在正文中——"
                    f"蓝图声明了映射但成稿漏写了这一环，故事功能缺失"
                )

    # ── 原帖表面母题禁词（防「同义词洗场景」） ──

    def _check_surface_motifs(self, draft_text: str, source_ir, r: ValidationResult):
        """改编稿必须脱离原帖的物理世界。

        n-gram 只能抓「逐字照抄」，抓不住「厨房→后厨、围裙→工作服」这种
        同义词换皮：实测这类样本 3-gram 重合率只有 7%，却把原帖的
        物理布景整套搬了过来。这里用母题词表做确定性拦截。
        """
        motifs = getattr(source_ir, "surface_motifs", None) or []
        if not motifs:
            return

        sim_cfg = _GATE.get("similarity", {})
        err_n = sim_cfg.get("surface_motif_error", 2)
        warn_n = sim_cfg.get("surface_motif_warn", 1)

        hit = [m for m in motifs if m and m in draft_text]
        if len(hit) >= err_n:
            r.add_error(
                f"母题门禁：改编稿命中 {len(hit)} 个原帖表面母题"
                f"（{'/'.join(hit)}）——物理世界没有真正更换，"
                f"属于同义词洗场景。必须把场景/道具/动作整体重构到新领域，"
                f"而不是换近义词"
            )
        elif len(hit) >= warn_n:
            r.add_warning(
                f"母题门禁：改编稿命中原帖表面母题（{'/'.join(hit)}），"
                f"注意是否只是换了近义词"
            )

    # ── 角色身份锚定（Issue: 高语境→低语境称谓坍塌） ──

    # 不透明昵称形态由 gate_rules.yaml patterns.opaque_nickname 定义

    def _check_entity_anchors(self, draft_text: str, blueprint, r: ValidationResult):
        """校验 blueprint.entities 中每个角色的身份锚定是否在正文落地。

        规则：
          1. intro_anchor 非空 → 该短语必须逐字出现在正文（error）
          2. intro_anchor 为空但称谓不透明（X哥/X姐/老X/小X）→ warning
             （称谓自身不自解释却没给交代，读者不知道这人是谁）
        """
        entities = getattr(blueprint, "entities", None) or []
        if not entities:
            return

        for card in entities:
            name = getattr(card, "name", "") or ""
            anchor = getattr(card, "intro_anchor", "") or ""
            role = getattr(card, "structural_role", "") or ""
            binding = getattr(card, "track_binding", "") or ""

            # ── 轨道绑定声明（防「偶发怪事」冒充制度常态）──
            if role and not binding:
                r.add_warning(
                    f"轨道绑定未声明：实体「{name}」（{role}）没有填写 track_binding——"
                    f"必须说明TA与主角是同一轨道/权力从属/利益共生，还是仅偶发交集。"
                    f"未声明时容易把偶发怪事当成制度常态来写"
                )
            elif binding and binding not in getattr(card, "TRACK_BINDINGS", ()):
                r.add_warning(
                    f"轨道绑定取值非法：实体「{name}」的 track_binding=「{binding}」，"
                    f"应为 same_track / power_subordinate / interest_symbiosis / none"
                )

            if anchor:
                # 祖先剥离标点后比对，容忍标点差异
                if self._anchor_missing(anchor, draft_text):
                    r.add_error(
                        f"角色悬空：实体「{name}」（{role}）的 intro_anchor"
                        f"「{anchor}」未出现在正文中——首次出场必须交代身份，"
                        f"严禁裸用称谓"
                    )
            else:
                # 称谓不透明且未给锚点
                if self._is_opaque_nickname(name) and name in draft_text:
                    r.add_warning(
                        f"角色称谓不透明：实体「{name}」（{role}）在正文中出现，"
                        f"但未提供 intro_anchor——读者无法判断该角色是谁、"
                        f"凭什么介入；建议在蓝图补齐首次出场的身份交代"
                    )

    @staticmethod
    def _anchor_missing(anchor: str, text: str) -> bool:
        """锚点精确命中检查：先比原串，再比去标点串（容忍标点差异）。"""
        if anchor in text:
            return False
        strip = lambda t: re.sub(r'[^\u4e00-\u9fff]', '', t)
        return strip(anchor) not in strip(text)

    @classmethod
    def _is_opaque_nickname(cls, name: str) -> bool:
        """判断称谓是否不透明（X哥/X姐/老X/小X）——形态定义在 gate_rules.yaml。"""
        if not name:
            return False
        return bool(_pattern("opaque_nickname").match(name))

    # ── 1. Schema 合法性 ──

    def _check_schema(self, ir, r: ValidationResult):
        """按体裁分派的必填约束——不同体裁启用的区块不同。

        genres.yaml 的 uses 决定该体裁需要哪些结构化区块：
          narrative_reversal → beat_sheet / particles / relations / entities
          deep_dive          → entities
          howto_checklist    → 无（只有 genre_slots）
          opinion_hot_take   → 无
        """
        from post_dna.models import load_genres

        if not ir.ir_id:
            r.add_error("ir_id 不能为空")
        if not ir.original_text:
            r.add_error("original_text 不能为空（必须由程序从源文件注入）")
        if not ir.topic:
            r.add_error("topic 不能为空")
        if not ir.style.perspective:
            r.add_error("style.perspective 不能为空")

        # 体裁未声明 → 不套任何体裁的结构要求（避免用叙事帖 Schema 硬绑别的体裁）
        # 具体缺口由 _check_genre_schema 给 warning
        genre = getattr(ir, "genre", "") or ""
        if genre:
            try:
                uses = set((load_genres().get(genre) or {}).get("uses") or [])
            except Exception:
                uses = set()
        else:
            uses = set()

        if "beat_sheet" in uses and not ir.beat_sheet:
            r.add_error(f"体裁「{genre}」要求 beat_sheet 非空（至少 1 拍）")
        if "beat_sheet" in uses and not ir.state_graph:
            r.add_error(f"体裁「{genre}」要求 state_graph 非空（至少 1 个状态转移）")

        for i, beat in enumerate(ir.beat_sheet):
            prefix = f"beat_sheet[{i}].{beat.id or '?'}"
            if not beat.id:
                r.add_error(f"{prefix}: id 不能为空")
            if not beat.exact_quote:
                r.add_error(f"{prefix}: exact_quote 不能为空")
            if not beat.surface_fact:
                r.add_error(f"{prefix}: surface_fact 不能为空")
            if not beat.implied_derivation:
                r.add_error(f"{prefix}: implied_derivation 不能为空")

        for j, st in enumerate(ir.state_graph):
            prefix = f"state_graph[{j}].{st.entity or '?'}"
            if not st.entity:
                r.add_error(f"{prefix}: entity 不能为空")
            if not st.from_state:
                r.add_error(f"{prefix}: from_state 不能为空")
            if not st.trigger_action:
                r.add_error(f"{prefix}: trigger_action 不能为空")
            if not st.to_state:
                r.add_error(f"{prefix}: to_state 不能为空")
            if not st.evidence_quotes:
                r.add_error(f"{prefix}: evidence_quotes 至少需要 1 条锚点")
            else:
                for k, eq in enumerate(st.evidence_quotes):
                    if not eq.strip():
                        r.add_error(f"{prefix}: evidence_quotes[{k}] 不能为空字符串")

    # ── 2. Beat Sheet 游标递增子串命中 ──

    def _check_beat_grounding(self, ir, r: ValidationResult):
        """每个 beat 的 exact_quote 必须是 original_text 的子串，且游标单调递增"""
        text = ir.original_text
        cursor = 0

        for i, beat in enumerate(ir.beat_sheet):
            q = beat.exact_quote
            if not q:
                continue

            # 精确子串查找（从 cursor 之后开始）
            pos = text.find(q, cursor)
            if pos == -1:
                # 尝试全文宽松查找（可能是游标断链，但仍需命中）
                pos_fallback = text.find(q)
                if pos_fallback == -1:
                    r.add_error(
                        f"beat_sheet[{i}].{beat.id}: exact_quote「{q[:30]}...」"
                        f"在 original_text 中未找到——疑似改字或脑补"
                    )
                else:
                    r.add_error(
                        f"beat_sheet[{i}].{beat.id}: exact_quote「{q[:30]}...」"
                        f"在文本中发现但位置({pos_fallback})早于前一拍游标({cursor})——"
                        f"节拍顺序与原文不一致"
                    )
            else:
                cursor = pos + len(q)

    # ── 3. State Graph 逐条证据精确子串命中 ──

    @staticmethod
    def _min_subsequence_window(needle: str, haystack: str) -> tuple[int, int, list[str]] | None:
        """在 haystack 中找包含 needle 为子序列的最短窗口。
        返回 (start, end, gaps)；gaps 是该窗口内被跳过的字。找不到返回 None。"""
        best = None
        for start in range(len(haystack)):
            if haystack[start] != needle[0]:
                continue
            gaps: list[str] = []
            pos = start
            ok = True
            for ch in needle:
                found = haystack.find(ch, pos)
                if found == -1:
                    ok = False
                    break
                if found > pos:
                    gaps.append(haystack[pos:found])
                pos = found + 1
            if ok:
                window_len = pos - start
                if best is None or window_len < best[1] - best[0]:
                    best = (start, pos, gaps)
        return best

    @staticmethod
    def _diagnose_mismatch(quote: str, text: str) -> str:
        """精确诊断 quote 与 text 的失配类型，返回可读的错误说明。"""
        # (a) 子序列 → 跳字/拼接（中间被删了字）
        window = IRValidator._min_subsequence_window(quote, text)
        if window is not None:
            _, _, gaps = window
            skipped = "".join(gaps)
            hint = f"中间漏掉「{skipped[:16]}」" if skipped else "字序被重排"
            return f"疑似跳字拼接——{hint}，必须为连续精确子串"

        # (b) 长度相近 → 改字
        best_ratio, best_span = 0.0, ""
        n = len(quote)
        for i in range(max(0, len(text) - n + 1)):
            span = text[i:i + n]
            same = sum(1 for a, b in zip(quote, span) if a == b)
            ratio = same / n if n else 0
            if ratio > best_ratio:
                best_ratio, best_span = ratio, span

        if best_ratio >= 0.6 and best_span:
            diffs = [
                f"「原={b} → 改={a}」"
                for a, b in zip(quote, best_span) if a != b
            ][:5]
            return (
                f"疑似改字——原文对应片段为「{best_span[:40]}」，"
                f"差异 {', '.join(diffs)}，相似度 {best_ratio:.0%}"
            )

        # (c) 其余 → 脑补
        return "在原文中找不到对应片段——疑似脑补，必须引用原文确切字句"

    def _check_state_evidence(self, ir, r: ValidationResult):
        """每条 evidence_quote 必须是 original_text 的精确子串"""
        text = ir.original_text

        for j, st in enumerate(ir.state_graph):
            for k, eq in enumerate(st.evidence_quotes):
                if not eq.strip():
                    continue
                if eq not in text:
                    diag = self._diagnose_mismatch(eq, text)
                    r.add_error(
                        f"state_graph[{j}].evidence_quotes[{k}]: "
                        f"「{eq[:40]}」不是原文连续子串——{diag}"
                    )

    # ── 4. 文风统计验证 ──

    def _check_style_computed(self, ir, r: ValidationResult):
        """确认自动计算字段已被填充（不应依赖手填）"""
        if not ir.style.sentence_lengths:
            r.add_error("style.sentence_lengths 未自动计算——请检查 from_dict 调用链")
        if not ir.style.punctuation_profile:
            r.add_error("style.punctuation_profile 未自动计算")
        if ir.style.avg_sentence_chars <= 0 and ir.original_text:
            r.add_error("style.avg_sentence_chars 未自动计算或为 0")

    # ── 5. 通用硬门禁（配置驱动） ──

    def _check_universal_gates(self, ir, r: ValidationResult):
        """跨题材通用硬门禁：视角禁词 + 节奏字数 + AI 腔"""
        text = ir.original_text
        perspective = ir.style.perspective

        # 视角禁词
        self._check_perspective_taboos(text, perspective, r)

        # 字数与节奏（原帖宽松检查，改编稿用动态对齐）
        self._check_rhythm_static(text, r)

        # AI 腔
        self._check_ai_cliches(text, r)

    # ── 视角禁词（从 gate_rules.yaml 读取） ──

    @staticmethod
    def _strip_quoted_dialogue(text: str) -> str:
        """剥离引号内对话，返回仅含叙事层文本的字符串。
        引号模式从 gate_rules.yaml 读取。"""
        return _pattern("quoted_dialogue").sub("", text)

    def _check_perspective_taboos(self, text: str, perspective: str, r: ValidationResult):
        """根据视角模式检查禁词。third_party_hearsay 模式下先剥离引号对话，
        再放行常见转述领起结构（如「我朋友说」「我听说」），最后做词表匹配。"""
        taboos_config = _GATE.get("perspective", {}).get("taboos", {})
        taboos = taboos_config.get(perspective, [])
        if not taboos:
            return

        # 剥离引号内对话——避免误杀台词中的「我认为」「我觉得」
        narrative_text = self._strip_quoted_dialogue(text)

        for taboo in taboos:
            # third_party_hearsay 模式：如果「我」在转述领起结构中，放行
            if perspective == 'third_party_hearsay' and taboo in narrative_text:
                # 检查是否被转述领起结构覆盖
                lines = narrative_text.strip().split('\n')
                blocked = False
                for line in lines:
                    if taboo in line:
                        if not _pattern("hearsay_leadin").match(line.strip()):
                            blocked = True
                            break
                if not blocked:
                    continue  # 所有含「我」的行都被转述领起覆盖，放行

            if taboo in narrative_text:
                r.add_error(f"视角违规（{perspective}）：出现禁词「{taboo}」")

    # ── 引号提示（规则 #6 辅助） ──

    def _check_quotation_marks(self, text: str, r: ValidationResult):
        """检测到口语对话行（含冒号+引语）但缺少成对双引号时给 warning。"""
        has_quote_pair = bool(re.search(r'[\u201c].*?[\u201d]', text))
        dialogue_lines = [ln for ln in text.strip().split('\n')
                          if re.search(r'[：:]\s*[^\u201c\u201d]', ln)]
        if dialogue_lines and not has_quote_pair:
            r.add_warning(
                f"检测到 {len(dialogue_lines)} 行口语对话但全篇缺少成对双引号"
                f"（\u201c\u201d）——建议发帖前人工补上"
            )

    # ── 静态字数节奏（用于原帖校验） ──

    def _check_rhythm_static(self, text: str, r: ValidationResult):
        """原帖字数与节奏检查：使用 gate_rules.yaml 的 rhythm 阈值"""
        rc = _GATE.get("rhythm", {})
        lines = [ln.strip() for ln in text.strip().split("\n") if ln.strip()]
        total = len(text.replace("\n", "").replace(" ", ""))

        min_chars = rc.get("min_total_chars", 40)
        max_chars = rc.get("max_total_chars", 300)
        max_ratio = rc.get("max_length_ratio", 6)

        if total < min_chars:
            r.add_warning(f"字数偏少（{total}）")
        if total > max_chars:
            r.add_error(f"字数过多（{total}），移动端读不完")
        if len(lines) >= 3:
            lengths = [len(ln) for ln in lines]
            if max(lengths) / (min(lengths) + 1) > max_ratio:
                r.add_warning("句式长度差异过大")

    # ── 动态句长节奏（用于改编稿校验，对照源 IR 风格基线） ──

    def _check_rhythm_advisory(self, draft_text: str, source_ir, r: ValidationResult):
        """节奏提示（仅 warning，不打回）：对照源 IR 的 StyleFingerprint 给参考。

        节奏属于网感判断，代码不做最终裁决——超出区间只提醒，由 Step 4 盲审定性。
        分句规则与 StyleFingerprint.compute_from_text() 一致——按换行符切分。
        所有阈值从 gate_rules.yaml 的 rhythm.adapted 读取。"""
        src_len = source_ir.style.sentence_lengths
        if not src_len:
            return

        lines = [ln.strip() for ln in draft_text.strip().split("\n") if ln.strip()]
        lengths = [len(ln) for ln in lines]

        src_avg = sum(src_len) / len(src_len)
        src_max = max(src_len)

        draft_avg = sum(lengths) / len(lengths) if lengths else 0
        draft_max = max(lengths) if lengths else 0

        rc = _GATE.get("rhythm", {})
        ac = rc.get("adapted", {})
        cnt_warn = ac.get("sentence_count_warn", 0.3)
        avg_warn = ac.get("avg_ratio_warn", 1.5)
        avg_err = ac.get("avg_ratio_error", 1.8)
        max_warn = ac.get("max_line_ratio_warn", 1.5)
        max_err = ac.get("max_line_ratio_error", 1.8)

        # 句数偏离
        if abs(len(lines) - len(src_len)) > max(2, len(src_len) * cnt_warn):
            r.add_warning(
                f"改编稿句数（{len(lines)}）与源帖（{len(src_len)}）偏差 >{cnt_warn*100:.0f}%"
            )

        # 平均句长
        if src_avg > 0 and draft_avg > 0:
            ratio = draft_avg / src_avg
            if ratio > avg_err or ratio < (1 / avg_err):
                r.add_warning(
                    f"改编稿平均句长（{draft_avg:.0f}字）与源帖（{src_avg:.0f}字）"
                    f"偏差 {ratio:.1f}x，超出 ±{avg_err:.1f}x 参考区间——节奏偏慢，建议 Step 4 盲审确认"
                )
            elif ratio > avg_warn or ratio < (1 / avg_warn):
                r.add_warning(
                    f"改编稿平均句长（{draft_avg:.0f}字）与源帖（{src_avg:.0f}字）"
                    f"偏差 {ratio:.1f}x，超出 ±{avg_warn:.1f}x 浮动区间"
                )

        # 极端句长
        if draft_max > src_max * max_err and draft_max > 80:
            r.add_warning(
                f"改编稿最长句（{draft_max}字）远超源帖最长句（{src_max}字，{max_err:.1f}x+），"
                f"单句信息过载——建议拆分"
            )
        elif draft_max > src_max * max_warn and draft_max > 80:
            r.add_warning(
                f"改编稿最长句（{draft_max}字）远超源帖最长句（{src_max}字），可能信息过载"
            )

    # ── AI 腔黑名单（从 gate_rules.yaml 读取） ──

    def _check_ai_cliches(self, text: str, r: ValidationResult):
        """检查全局 AI 腔/说教词"""
        cliches = _GATE.get("universal_ai_cliches", [])
        for phrase in cliches:
            if phrase and phrase in text:
                r.add_error(f"AI 腔检测：出现「{phrase}」（跨题材通用黑名单）")

    # ── n-gram 查重 ──

    def _check_ngram_dedup(self, draft_text: str, original_text: str, r: ValidationResult):
        """防洗稿门禁：两道检查同时生效。

        1. 3-gram Jaccard 重合率（整体洗稿程度）
        2. 最长连续相同子串（整句照抄）——这是换词洗稿的致命特征：
           改动个别名词后 Jaccard 会掉到 50% 左右看似"还行"，
           但保留的原句仍是一字不差的连续片段。
        """
        sim_cfg = _GATE.get("similarity", {})
        n = sim_cfg.get("ngram_n", 3)
        warn_threshold = sim_cfg.get("warn_threshold", 0.25)
        error_threshold = sim_cfg.get("error_threshold", 0.35)
        lcs_warn = sim_cfg.get("longest_common_warn", 10)
        lcs_error = sim_cfg.get("longest_common_error", 12)

        if draft_text == original_text:
            r.add_error("相似度门禁：改编稿与原帖逐字相同")
            return

        # ── 检查 1：3-gram Jaccard ──
        orig_ngrams = {original_text[i:i+n] for i in range(len(original_text) - n + 1)}
        draft_ngrams = {draft_text[i:i+n] for i in range(len(draft_text) - n + 1)}
        if orig_ngrams and draft_ngrams:
            overlap = len(orig_ngrams & draft_ngrams) / max(len(orig_ngrams | draft_ngrams), 1)
            if overlap > error_threshold:
                r.add_error(
                    f"相似度门禁：与原帖 {n}-gram 重合率 {overlap:.0%}"
                    f"（> {error_threshold:.0%} 硬上限），属于换词洗稿——打回重写"
                )
            elif overlap > warn_threshold:
                r.add_warning(
                    f"相似度门禁：与原帖 {n}-gram 重合率 {overlap:.0%}"
                    f"（> {warn_threshold:.0%}），句式结构可能过度沿用原帖"
                )

        # ── 检查 2：最长连续相同子串 ──
        seg_len, seg, seg_from = self._longest_common_segment(original_text, draft_text)
        if seg_len >= lcs_error:
            r.add_error(
                f"相似度门禁：与原帖存在连续 {seg_len} 个汉字完全一致"
                f"（≥{lcs_error} 硬上限）——照抄原句，必须重写该段。"
                f"命中片段：「{seg[:40]}」"
            )
        elif seg_len >= lcs_warn:
            r.add_warning(
                f"相似度门禁：与原帖存在连续 {seg_len} 个汉字一致"
                f"（≥{lcs_warn}），措辞沿用偏多。命中片段：「{seg[:40]}」"
            )

    @staticmethod
    def _longest_common_segment(a: str, b: str) -> tuple[int, str, str]:
        """求两段文本剥离标点后最长的连续公共子串。
        返回 (纯汉字长度, 原文字面片段, 草稿字面片段)。"""
        def strip_with_map(t: str) -> tuple[str, list[int]]:
            chars, idx = [], []
            for i, ch in enumerate(t):
                if '\u4e00' <= ch <= '\u9fff':
                    chars.append(ch)
                    idx.append(i)
            return ''.join(chars), idx

        ca, ia = strip_with_map(a)
        cb, ib = strip_with_map(b)
        if not ca or not cb:
            return 0, "", ""

        best = 0
        end_a = end_b = 0
        prev = [0] * (len(cb) + 1)
        for i in range(1, len(ca) + 1):
            cur = [0] * (len(cb) + 1)
            for j in range(1, len(cb) + 1):
                if ca[i - 1] == cb[j - 1]:
                    cur[j] = prev[j - 1] + 1
                    if cur[j] > best:
                        best = cur[j]
                        end_a, end_b = i, j
            prev = cur

        if best == 0:
            return 0, "", ""
        # 还原成带标点的原字面片段
        a_start = ia[end_a - best]
        a_end = ia[end_a - 1]
        b_start = ib[end_b - best]
        b_end = ib[end_b - 1]
        return best, a[a_start:a_end + 1], b[b_start:b_end + 1]


def validate_ir(ir) -> ValidationResult:
    """对 NarrativeIR 执行通用校验"""
    return IRValidator().validate(ir)


def validate_adapted_post(draft_text: str, source_ir, blueprint=None) -> ValidationResult:
    """校验改编后的新帖：视角合规 + 动态节奏 + AI 腔 + n-gram 查重 + 角色锚定"""
    return IRValidator().validate_adapted_post(draft_text, source_ir, blueprint)
