"""
post_dna.validator — 自动化硬校验流水线

四道防线：
  1. 视角隔离检查   — 转述外壳完整性
  2. 要素完整度检查 — 身份张力/空间站位/沉默异常/否认断联/延迟回收 五环齐全
  3. 降级防线检查   — 替换后是否还保留多义留白
  4. 节奏与字数检查 — 防小作文化

原则：零硬编码。所有降级词库、校验参数从 YAML 配置读取。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

from post_dna.models import PostDNA, SentenceSlot


# ═══════════════════════════════════════════════════════════════════════════════
# 加载门禁配置
# ═══════════════════════════════════════════════════════════════════════════════

def _load_gate_rules() -> dict:
    """从 config/gate_rules.yaml 加载门禁配置，缺失则报错"""
    from post_dna.paths import CONFIG_DIR
    path = CONFIG_DIR / "gate_rules.yaml"
    if not path.exists():
        raise FileNotFoundError(f"缺少门禁配置: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


_GATE = _load_gate_rules()


# ═══════════════════════════════════════════════════════════════════════════════
# 校验结果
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
        if self.scores:
            lines.append("  评分:")
            for k, v in self.scores.items():
                lines.append(f"    {k}: {v:.1f}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# 校验器
# ═══════════════════════════════════════════════════════════════════════════════

class Validator:
    """四道防线硬校验"""

    def validate_dna(self, dna: PostDNA) -> ValidationResult:
        """验证 DNA 模板本身的结构完整性"""
        r = ValidationResult()

        # 1. 句子编号连续
        sids = [s.id for s in dna.sentences]
        expected = [f"S{i:02d}" for i in range(1, len(dna.sentences) + 1)]
        if sids != expected:
            r.add_error(f"句子编号不连续：期望 {expected}，实际 {sids}")

        # 2. 必须有 3~8 句
        if len(dna.sentences) < 3:
            r.add_error(f"句子太少（{len(dna.sentences)}），至少需要 3 句")
        if len(dna.sentences) > 12:
            r.add_warning(f"句子偏多（{len(dna.sentences)}），移动端可能看不完")

        # 3. 每句至少有一个槽位
        for s in dna.sentences:
            if not s.slots:
                r.add_error(f"{s.id} 没有任何槽位")
            # 模板中的占位符必须全在 slots 里有对应
            placeholders = re.findall(r"\{(\w+)\}", s.template)
            for ph in placeholders:
                if ph not in s.slots:
                    r.add_error(f"{s.id} 模板引用了未定义的槽位 {{{ph}}}")

        # 4. 共指边指向的槽位必须存在
        for edge in dna.relation_graph.coref_edges:
            for path in edge.slot_paths:
                if dna.get_slot(path) is None:
                    r.add_error(f"共指边引用不存在的槽位: {path}")

        # 5. 降级红线必须显式配置（禁止兜底/降级，缺配置直接报错）
        guard = dna.narrative_guardrails
        if not guard.downgrade_spoilers:
            r.add_error("未配置 narrative_guardrails.downgrade_spoilers（写死悬念的词），拒绝使用兜底词库")
        if not guard.downgrade_moral_closers:
            r.add_error("未配置 narrative_guardrails.downgrade_moral_closers（替读者下定论的结尾）")
        if not guard.downgrade_official_openers:
            r.add_error("未配置 narrative_guardrails.downgrade_official_openers（官方腔开头）")
        if not guard.element_patterns:
            r.add_error("未配置 narrative_guardrails.element_patterns（五环要素检测规则）")
        if guard.perspective_mode == "third_party_hearsay" and not guard.hearsay_markers:
            r.add_error("perspective_mode=third_party_hearsay 时必须配置 narrative_guardrails.hearsay_markers")

        # 6. kind_registry 必须覆盖 align 中出现的所有 kind
        declared = set(dna.kind_registry.keys())
        used = {a.kind for s in dna.sentences for a in s.align.values() if a.kind}
        missing = used - declared
        if missing:
            r.add_error(f"align 使用了未在 kind_registry 声明的 kind: {sorted(missing)}")

        # 7. 备选池可生成性检查：每个 alternatives 值替换后仍须通过四道防线
        #    （防止「红线只覆盖原文，一换备选词就被自己的门禁打回」）
        self._check_alternatives_consistency(dna, r)

        # 8. 题材包关系结构检查：theme_bundle 是否保持了原帖的接触必然性/退出成本/身份边界
        self._check_theme_bundle_consistency(dna, r)

        # 9. 要素模式检查：是否有用原帖词表代替功能定义的封闭枚举
        self._check_pattern_quality(dna, r)

        # 10. 场景变化检查：theme bundle 是否换了场景
        self._check_scene_variation(dna, r)

        # 11. 题材包覆盖率：无 theme_bundles 的模板给 warning
        if not dna.theme_bundles:
            r.add_warning("缺少 theme_bundles：至少应有一个题材包（即使是与原帖相同的原始题材）。deconstructor 产出或 expand 生成。")

        # 12. 发动机类型：engine_type 为空则 warning
        if not dna.engine_and_fuel.engine_type:
            engine_list = _GATE.get("engine_types", ["越界暗示"])
            r.add_warning(f"缺少 engine_type：应从 engines.md 选取枚举值（{' | '.join(engine_list)}）")

        # 13. 性别可读性：gender_locks 有冲突时 warning
        gl = dna.narrative_guardrails.gender_locks
        if gl and gl.get("conflict"):
            r.add_warning(
                f"性别可读性冲突：模板固定代词「{gl.get('template_pronoun', '?')}」"
                f"与关系名词默认性别「{gl.get('rel_default_gender', '?')}」不匹配。"
                f"建议在 REL 槽位值中显式标注性别（如「女校车司机」）。"
            )

        # 14. 托管链对齐：custody_path 与 rediscovery_trigger 是否一致
        ss = dna.scene_system
        if ss.custody_path and ss.rediscovery_trigger:
            if ss.rediscovery_trigger not in ss.custody_path and ss.rediscovery_trigger[:2] not in ss.custody_path:
                r.add_warning(
                    f"信物托管链可能断裂：回收触发「{ss.rediscovery_trigger}」"
                    f"与托管路径「{ss.custody_path[:40]}」不一致。"
                    f"回收动作必须作用于信物滞留的那个空间/物件。"
                )

        return r

    # ---- 备选池自洽性 ----

    def _render_with(self, dna: PostDNA, overrides: dict[str, str]) -> str:
        """按 S03.PROP_FULL → 值 的展平覆盖渲染；共指实体自动传播短称。"""
        flat = dict(overrides)
        # 共指传播
        for edge in dna.relation_graph.coref_edges:
            touched = [p for p in edge.slot_paths if p in flat]
            if not touched:
                continue
            full = flat[touched[0]]
            for p in edge.slot_paths:
                if edge.shorten_from and p != edge.shorten_from:
                    flat[p] = edge.short_form(full)
                else:
                    flat[p] = full
        by_sentence: dict[str, dict[str, str]] = {}
        for path, val in flat.items():
            sid, code = path.split(".", 1)
            by_sentence.setdefault(sid, {})[code] = val
        return dna.render_with_overrides(by_sentence)

    def _check_alternatives_consistency(self, dna: PostDNA, r: ValidationResult):
        """对每个槽位的每个备选值，模拟替换后跑一遍四道防线。"""
        guard = dna.narrative_guardrails
        if not guard.element_patterns:
            # 已在前面报过缺配置，这里不重复
            return

        for s in dna.sentences:
            for code, sv in s.slots.items():
                for alt in sv.alternatives:
                    if not alt or alt == sv.value:
                        continue
                    text = self._render_with(dna, {f"{s.id}.{code}": alt})
                    probe = ValidationResult()
                    ovr = {s.id: {code: alt}}
                    self._check_perspective(text, dna, probe)
                    self._check_elements(text, dna, probe, ovr)
                    self._check_downgrade(text, ovr, dna, probe)
                    if probe.errors:
                        others = [a for a in sv.alternatives if a != alt][:5]
                        r.add_error(
                            f"{s.id}.{code} 的备选值「{alt}」替换后不合格："
                            + "；".join(probe.errors[:2])
                            + f"。该槽位其余备选值：{'、'.join(others) or '无'}"
                            + "（应放宽 element_patterns / hearsay_markers 以覆盖全部备选值）"
                        )

    def validate_post(
        self, text: str, dna: PostDNA, overrides: dict[str, dict[str, str]]
    ) -> ValidationResult:
        """验证一条生成的新帖是否满足全部防线"""
        r = ValidationResult()

        # ── 防线 1: 视角隔离 ──
        self._check_perspective(text, dna, r)

        # ── 防线 2: 要素完整度 ──
        self._check_elements(text, dna, r, overrides)

        # ── 防线 3: 降级防线 ──
        self._check_downgrade(text, overrides, dna, r)

        # ── 防线 4: 节奏与字数 ──
        self._check_rhythm(text, r)

        # ── 防线 5: 生成文本可读性 ──
        self._check_readability(text, dna, overrides, r)

        return r

    # ---- 防线 1 ----

    def _check_perspective(self, text: str, dna: PostDNA, r: ValidationResult):
        mode = dna.narrative_guardrails.perspective_mode
        if mode == "third_party_hearsay":
            pc = _GATE.get("perspective", {})
            fp_pattern = pc.get("first_person_pattern", r"^我[^们]")
            if re.search(fp_pattern, text):
                r.add_error(pc.get("first_person_error", "视角违规：禁止第一人称直述"))
            markers = dna.narrative_guardrails.hearsay_markers
            if not any(m and m in text for m in markers):
                r.add_error(f"未检测到转述外壳（期望其一：{'/'.join(markers)}）")

    # ---- 防线 2 ----

    def _check_elements(self, text: str, dna: PostDNA, r: ValidationResult,
                        overrides: dict[str, dict[str, str]] | None = None):
        """检查要素是否齐全。element_patterns 支持三种模式：

        形态 A（槽位绑定 + regex）：
            element_patterns:
              否认行为:
                slots: ["S04.STMT_DENY"]
                patterns: ["(不是|不认识|认错|搞错|没看见|不喜欢|不戴)"]
           → 只检查指定槽位的实际取值是否匹配 patterns。

        形态 B（槽位绑定 + presence）：
            element_patterns:
              空间站位:
                slots: ["S02.SPACE_01", "S03.SPACE_01"]
                mode: "presence"
           → 只检查槽位是否有值，不限制具体内容。空间/场景类要素推荐此模式。

        形态 C（兼容，全文正则）：
            element_patterns:
              deny: ["(不是|不认识)"]
           → 在整篇文章里搜索，容易因组合变化误判。
        """
        patterns = dna.narrative_guardrails.element_patterns
        if not patterns:
            r.add_error("未配置 element_patterns，无法检查要素完整度")
            return

        flat: dict[str, str] = {}
        for sid, ovr in (overrides or {}).items():
            for code, val in ovr.items():
                flat[f"{sid}.{code}"] = val

        missed = []
        for element_name, spec in patterns.items():
            if isinstance(spec, dict):
                slots = spec.get("slots") or []
                mode = spec.get("mode", "regex")
                pats = spec.get("patterns") or []
                if not slots:
                    r.add_error(f"要素「{element_name}」配置了对象形态但没给 slots")
                    continue
                values = []
                for path in slots:
                    if "." not in path:
                        r.add_error(f"要素「{element_name}」的槽位路径非法：{path}")
                        continue
                    if path in flat:
                        values.append(flat[path])
                    else:
                        sv = dna.get_slot(path)
                        if sv is not None:
                            values.append(sv.value)

                if mode == "presence":
                    ok = bool(values) and all(v.strip() for v in values)
                else:
                    ok = bool(values) and (not pats or any(
                        re.search(p, v) for p in pats if p for v in values))
                if not ok:
                    missed.append(element_name)
            else:
                # 形态 C：全文正则
                if not any(re.search(p, text) for p in spec if p):
                    missed.append(element_name)

        if missed:
            r.add_error(f"要素缺失（{'/'.join(missed)}），张力不足")

    # ---- 防线 3 ----

    def _check_theme_bundle_consistency(self, dna: PostDNA, r: ValidationResult):
        """题材包关系结构 + 动作力学等价性检查"""
        # 关系结构
        orig_rs = None
        for f in dna.engine_and_fuel.fuel_factors:
            if f.relation_structure and f.relation_structure.necessity:
                orig_rs = f.relation_structure
                break
        # 动作力学
        orig_am = None
        for f in dna.engine_and_fuel.fuel_factors:
            if f.action_mechanics and f.action_mechanics.cutoff_scope:
                orig_am = f.action_mechanics
                break

        for bundle in dna.theme_bundles:
            sc = " ".join(bundle.self_consistency).lower()
            if orig_rs:
                rk = _GATE.get("relation_structure_keywords", {})
                missing = []
                for kw in rk.get("contact_necessity", ["必然"]):
                    if kw in sc:
                        break
                else:
                    missing.append("接触必然性来源")
                for kw in rk.get("exit_cost", ["退出"]):
                    if kw in sc:
                        break
                else:
                    missing.append("退出成本")
                for kw in rk.get("identity_boundary", ["身份"]):
                    if kw in sc:
                        break
                else:
                    missing.append("身份边界")
                if missing:
                    r.add_warning(
                        f"题材「{bundle.name}」self_consistency 未覆盖关系结构（{'/'.join(missing)}）。"
                        f"原帖有结构必然接触（{orig_rs.necessity}），新题材需说明等效的关系结构。"
                    )

            if orig_am:
                am_missing = []
                if orig_am.cutoff_scope and ("渠道" not in sc and "关系级" not in sc):
                    am_missing.append(f"断联范围（原帖={orig_am.cutoff_scope}）")
                if orig_am.preconditions and ("共在" not in sc and "在场" not in sc and "前提" not in sc and "同一" not in sc):
                    am_missing.append(f"反应动作前提（原帖={orig_am.preconditions[:30]}）")
                if am_missing:
                    r.add_warning(
                        f"题材「{bundle.name}」self_consistency 未覆盖动作力学（{'/'.join(am_missing)}）。"
                        f"原帖动作有结构参数，新题材需逐项说明等价性。"
                    )

    def _check_pattern_quality(self, dna: PostDNA, r: ValidationResult):
        """检查 element_patterns 是否用了原帖词表代替功能定义"""
        if not dna.sentences:
            return
        original_text = "\n".join(s.raw for s in dna.sentences)

        for name, spec in dna.narrative_guardrails.element_patterns.items():
            if not isinstance(spec, dict):
                continue
            mode = spec.get("mode", "regex")
            if mode == "presence":
                continue  # presence 模式不存在这个问题
            pats = spec.get("patterns") or []
            if not pats:
                continue
            # 检查是否所有正则分支都能在原帖中找到字面匹配
            all_literal = True
            for p in pats:
                if not p:
                    continue
                alternatives = p.strip("()").split("|")
                found_any = any(alt in original_text for alt in alternatives)
                if not found_any:
                    all_literal = False
                    break
            if all_literal:
                r.add_warning(
                    f"要素「{name}」的 patterns 全部可在原帖原文中找到——"
                    f"这不是功能定义，是原帖词表的封闭枚举。建议：空间/场景类改 mode:presence，"
                    f"信物/动作类写开放类正则（如去掉具体颜色、加入更多变体）。"
                )

    def _check_scene_variation(self, dna: PostDNA, r: ValidationResult):
        """题材包场景距离 + 钩子句变化检查"""
        ss = dna.scene_system
        if not ss.contact_space and not ss.contact_mode:
            return
        orig_fields = {
            "contact_space": ss.contact_space,
            "contact_mode": ss.contact_mode,
            "token_resting_place": ss.token_resting_place,
            "rediscovery_trigger": ss.rediscovery_trigger,
        }
        for bundle in dna.theme_bundles:
            bs = bundle.scene_system
            if not bs:
                r.add_error(
                    f"题材「{bundle.name}」缺少 scene_system。"
                    f"每个题材包必须声明自己的场景（contact_space/contact_mode/token_resting_place/rediscovery_trigger）。"
                )
                continue
            # Scene distance: count how many fields are the same as original
            same = 0
            for k, orig_v in orig_fields.items():
                if orig_v and bs.get(k) and bs[k] == orig_v:
                    same += 1
            if same >= 3:
                r.add_error(
                    f"题材「{bundle.name}」场景与原帖相同 {same}/4 项（≥3）。"
                    f"题材包必须换场景（至少换 2 项）。若确不换，tension_level 必须标 weaker。"
                )
            elif same >= 2:
                r.add_warning(
                    f"题材「{bundle.name}」场景与原帖相同 {same}/4 项。建议换更多场景元素。"
                )
            # Hook sentence check: S01 slots should differ from original
            s01_orig = {}
            for s in dna.sentences:
                if s.id == "S01":
                    s01_orig = {code: sv.value for code, sv in s.slots.items()}
                    break
            s01_bundle = bundle.slots.get("S01", {})
            if s01_orig and s01_bundle:
                hooks_unchanged = []
                for code, orig_val in s01_orig.items():
                    if s01_bundle.get(code) == orig_val:
                        hooks_unchanged.append(code)
                if len(hooks_unchanged) == len(s01_orig):
                    r.add_warning(
                        f"题材「{bundle.name}」的钩子句（S01）与原帖逐字相同——"
                        f"钩子是可变的槽位，默认可换。若必须保留原句，请在 self_consistency 中说明理由。"
                    )

    def _check_downgrade(
        self, text: str, overrides: dict[str, dict[str, str]], dna: PostDNA, r: ValidationResult
    ):
        """降级防线：全部降级词库从 DNA YAML 的 narrative_guardrails 读取"""
        guard = dna.narrative_guardrails

        for word in guard.downgrade_spoilers:
            if word and word in text:
                r.add_error(f"降级（写死悬念）：文本中出现「{word}」")

        for phrase in guard.downgrade_official_openers:
            if phrase and text.startswith(phrase):
                r.add_error(f"降级（官方腔开头）：「{phrase}」")

        for phrase in guard.downgrade_moral_closers:
            if phrase and phrase in text:
                r.add_error(f"降级（替读者下定论）：「{phrase}」")

        # 3d. 检查替换的变量是否过于直白（与 dna 中定义的约束做对比）
        for sid, ovr in overrides.items():
            sent = dna.get_sentence(sid)
            if not sent:
                continue
            for code, new_val in ovr.items():
                sv = sent.slots.get(code)
                if not sv or not sv.constraint:
                    continue
                # 如果原始约束说"多义留白"，但新值只有一个意思 → 警告
                if "多义" in sv.constraint or "留白" in sv.constraint:
                    if len(new_val) > 15:
                        r.add_warning(
                            f"{sid}.{code} 替换值「{new_val}」偏长，可能削弱留白效果"
                        )

    # ---- 防线 4 ----

    def _check_rhythm(self, text: str, r: ValidationResult):
        """字数与节奏。阈值从 gate_rules.yaml 读取。"""
        lines = [ln.strip() for ln in text.strip().split("\n") if ln.strip()]
        total = len(text.replace("\n", "").replace(" ", ""))

        rc = _GATE.get("rhythm", {})
        min_chars = rc.get("min_total_chars", 40)
        max_chars = rc.get("max_total_chars", 300)
        warn_line = rc.get("max_line_chars", 60)
        err_line = rc.get("error_line_chars", 100)
        max_ratio = rc.get("max_length_ratio", 6)

        if total < min_chars:
            r.add_warning(f"字数偏少（{total}），信息量可能不够")
        if total > max_chars:
            r.add_error(f"字数过多（{total}），移动端读不完，请压到 {max_chars} 以内")

        for i, ln in enumerate(lines):
            n = len(ln)
            if n > warn_line:
                r.add_warning(f"第 {i+1} 句偏长（{n} 字），建议拆分: {ln[:30]}...")
            if n > err_line:
                r.add_error(f"第 {i+1} 句过长（{n} 字），必须拆分")

        if len(lines) >= 3:
            lengths = [len(ln) for ln in lines]
            if max(lengths) / (min(lengths) + 1) > max_ratio:
                r.add_warning("句式长度差异过大，可能影响阅读流畅性")

    def _check_readability(self, text: str, dna: PostDNA,
                           overrides: dict[str, dict[str, str]], r: ValidationResult):
        """生成文本可读性检查：防共指短称派生错位、重复碎片"""
        # 1. 共指传播后的回读校验——检测短称出现在不兼容句法位置
        rcfg = _GATE.get("readability", {})
        garbled = rcfg.get("garbled_patterns", [])
        for item in garbled:
            if isinstance(item, dict) and item.get("pattern"):
                if re.search(item["pattern"], text):
                    r.add_error(f"可读性检查：{item.get('description', '疑似共指传播错误')}。")

        # 2. 过短的行

        # 2. 过短的行（少于3个字符）——通常是派生/传播错误
        lines = [ln.strip() for ln in text.strip().split("\n") if ln.strip()]
        for ln in lines:
            if len(ln) < 3:
                r.add_error(f"可读性检查：存在极短行「{ln}」，疑似共指传播产生碎片文本。")

        # 3. 槽位值与固定文本拼接处检查：模板残留标记
        residue_pat = rcfg.get("template_residue_pattern", r"[{$]")
        if re.search(residue_pat, text):
            r.add_error(f"可读性检查：{rcfg.get('template_residue_description', '模板残留')}。")

        # 4. 相似度门禁

        # 4. 相似度门禁：与原帖逐字相同或高度相似
        original = dna.render()
        if text == original:
            r.add_error("相似度门禁：生成文本与原帖逐字相同，这不是变体而是原版复刻。")
        else:
            # 字符级 n-gram 重合率
            n = 3
            orig_ngrams = {original[i:i+n] for i in range(len(original) - n + 1)}
            text_ngrams = {text[i:i+n] for i in range(len(text) - n + 1)}
            if orig_ngrams and text_ngrams:
                overlap = len(orig_ngrams & text_ngrams) / max(len(orig_ngrams | text_ngrams), 1)
                if overlap > 0.85:
                    r.add_warning(f"相似度门禁：变体与原帖 3-gram 重合率 {overlap:.0%} (>85%)，近乎复刻。考虑换题材或调整更多变量。")


# ═══════════════════════════════════════════════════════════════════════════════
# 快捷函数
# ═══════════════════════════════════════════════════════════════════════════════

_default_validator = Validator()


def validate_post(
    text: str, dna: PostDNA, overrides: dict[str, dict[str, str]] | None = None
) -> ValidationResult:
    return _default_validator.validate_post(text, dna, overrides or {})


def validate_dna(dna: PostDNA) -> ValidationResult:
    return _default_validator.validate_dna(dna)