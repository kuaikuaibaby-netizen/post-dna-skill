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

        # 15. 共指链短称显式化 (Issue #10)：参与共指的引用槽位缺少 short_form → warning
        coref_ref_paths: set[str] = set()
        for edge in dna.relation_graph.coref_edges:
            if edge.shorten_from:
                for p in edge.slot_paths:
                    if p != edge.shorten_from:
                        coref_ref_paths.add(p)
        for path in coref_ref_paths:
            sv = dna.get_slot(path)
            if sv and not sv.short_form:
                # 全称 ≤3 汉字 → 短称同全称，无需显式填写
                full_sv = dna.get_slot(
                    next((e.shorten_from for e in dna.relation_graph.coref_edges
                          if path in e.slot_paths and e.shorten_from), ""))
                full_val = full_sv.value if full_sv else ""
                cn_chars = re.findall(r"[\u4e00-\u9fff]", full_val)
                if len(cn_chars) <= 3:
                    continue
                r.add_warning(
                    f"共指槽位 {path} 缺少显式 short_form。"
                    f"当前全称「{full_val}」，兜底切尾可能不准（如'粉色保温杯'→'温杯'）。"
                    f"建议填写 short_form 字段。"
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
        """题材包关系结构 + 动作力学等价性检查 + 逐字段镜像核对 (Issue #9)"""
        # 收集原帖的关系结构与动作力学
        orig_rs = None
        for f in dna.engine_and_fuel.fuel_factors:
            if f.relation_structure and f.relation_structure.necessity:
                orig_rs = f.relation_structure
                break
        orig_am = None
        for f in dna.engine_and_fuel.fuel_factors:
            if f.action_mechanics and f.action_mechanics.cutoff_scope:
                orig_am = f.action_mechanics
                break

        for bundle in dna.theme_bundles:
            sc = " ".join(bundle.self_consistency).lower()

            # ── 原有：self_consistency 关键词覆盖检查 ──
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

            # ── ★ Issue #9: 逐字段结构化核对 ──
            self._check_theme_bundle_mirror_fields(dna, bundle, orig_rs, orig_am, r)

    def _check_theme_bundle_mirror_fields(
        self, dna: PostDNA, bundle, orig_rs, orig_am, r: ValidationResult
    ):
        """Issue #9: 题材包逐字段镜像原帖 schema 的结构化核对。

        检查项：
          1. relation_structure — 四键齐全 + necessity 等级相等
          2. mediator_type — 原帖 person → 新包非 person 且无等价说明 → error
          3. factor_equivalents — 每个 fuel_factor 有对应条目
          4. token_provenance — 信物归属强度声明（否认类发动机→warning）
        """
        name = getattr(bundle, 'name', '?')

        # ── 1. relation_structure 逐字段核对 ──
        bundle_rs = bundle.relation_structure
        if orig_rs and orig_rs.necessity:
            if bundle_rs is None or bundle_rs.is_empty() if hasattr(bundle_rs, 'is_empty') else not bundle_rs.necessity:
                r.add_error(
                    f"题材「{name}」缺少 relation_structure。"
                    f"原帖有结构接触关系（necessity={orig_rs.necessity}），题材包必须逐字段声明等效结构。"
                )
            else:
                # necessity 等级必须相等
                if bundle_rs.necessity and orig_rs.necessity:
                    if bundle_rs.necessity != orig_rs.necessity:
                        r.add_error(
                            f"题材「{name}」relation_structure.necessity 等级不匹配："
                            f"原帖={orig_rs.necessity}，题材包={bundle_rs.necessity}。"
                            f"结构必然≠习惯形成≠自愿选择，等级必须相等。"
                        )
                # 其余三键非空检查
                missing_keys = []
                if not bundle_rs.mediated_by:
                    missing_keys.append("mediated_by")
                if not bundle_rs.exit_cost:
                    missing_keys.append("exit_cost")
                if not bundle_rs.identity_boundary:
                    missing_keys.append("identity_boundary")
                if missing_keys:
                    r.add_error(
                        f"题材「{name}」relation_structure 缺失键：{'/'.join(missing_keys)}。"
                        f"结构字段缺失一律 error，不用 warning 兜底。"
                    )

        # ── 2. mediator_type 检查 ──
        if orig_rs and orig_rs.mediated_by:
            # 从原帖 mediated_by 推导中介类型
            orig_mediator_is_person = bool(
                re.search(r"女儿|儿子|朋友|同事|同学|老师|教练|邻居|亲戚|家人|父母|孩子",
                           orig_rs.mediated_by)
            )
            if orig_mediator_is_person and bundle.mediator_type:
                if bundle.mediator_type != "person":
                    # 原帖中介是人，新包不是人 → 必须在 self_consistency 或 factor_equivalents 中有等价说明
                    has_explanation = False
                    for fe in bundle.factor_equivalents:
                        if fe.derivation and ("中介" in fe.derivation or
                                               "接触" in fe.derivation or
                                               "见面" in fe.derivation or
                                               "持续" in fe.derivation):
                            has_explanation = True
                            break
                    if not has_explanation:
                        sc_text = " ".join(bundle.self_consistency)
                        if not ("中介" in sc_text or "接触" in sc_text or
                                "见面" in sc_text or "持续" in sc_text):
                            r.add_error(
                                f"题材「{name}」中介降级：原帖中介是 person（{orig_rs.mediated_by}），"
                                f"题材包 mediator_type={bundle.mediator_type}（非 person）。"
                                f"必须在 self_consistency 或 factor_equivalents 中写明推导链如何等价，"
                                f"否则 error。"
                            )
            elif orig_mediator_is_person and not bundle.mediator_type:
                r.add_error(
                    f"题材「{name}」缺少 mediator_type 声明。"
                    f"原帖中介是人（{orig_rs.mediated_by}），题材包必须显式声明 mediator_type。"
                )

        # ── 3. factor_equivalents 逐要素核对 ──
        orig_factors = {f.factor_name: f for f in dna.engine_and_fuel.fuel_factors}
        bundle_fe_map = {fe.factor_name: fe for fe in bundle.factor_equivalents}

        for fname, ff in orig_factors.items():
            if fname not in bundle_fe_map:
                r.add_error(
                    f"题材「{name}」缺少 fuel_factor「{fname}」的等价条目。"
                    f"原帖每个 fuel_factor 都必须在 factor_equivalents 中有对应条目（条目缺失=error）。"
                )
            else:
                fe = bundle_fe_map[fname]
                if not fe.bundle_value:
                    r.add_error(
                        f"题材「{name}」factor_equivalents「{fname}」的 bundle_value 为空。"
                        f"必须填写新题材中承担该要素的具体值。"
                    )
                if not fe.derivation:
                    r.add_warning(
                        f"题材「{name}」factor_equivalents「{fname}」缺少 derivation。"
                        f"应写明该值在新题材里如何产生与原帖同构的读者推导。"
                    )

        # ── 4. token_provenance 信物归属检查 ──
        # 判断原帖引擎是否依赖「信物归属铁证」
        denial_engines = {"越界暗示", "延迟顿悟", "善意被误解", "身份错位"}
        engine_type = dna.engine_and_fuel.engine_type

        if engine_type in denial_engines:
            if not bundle.token_provenance:
                r.add_warning(
                    f"题材「{name}」发动机类型为「{engine_type}」，信物归属强度至关紧要，"
                    f"但未填写 token_provenance。请说明为什么信物在滞留地出现时归属无可辩驳。"
                )
            elif "可争议" in bundle.token_provenance or "不明确" in bundle.token_provenance:
                r.add_warning(
                    f"题材「{name}」token_provenance 声明为「{bundle.token_provenance}」——"
                    f"信物归属可争议时，否认就变成了 plausible 真话，发动机会熄火。"
                    f"否认类发动机的信物必须满足「归属铁证」。"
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
# 通用 IR 校验器 — 阶段 B（零 engine_type 分支 / 所有词表从 gate_rules.yaml 读取）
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

        # ── 5. 通用硬门禁（视角禁词、节奏、AI 腔） ──
        self._check_universal_gates(ir, r)

        return r

    def validate_adapted_post(self, draft_text: str, source_ir, blueprint=None) -> ValidationResult:
        """校验改编后的新帖：视角合规 + 动态节奏 + AI 腔 + n-gram 查重 + 引号提示。
        source_ir 提供原始帖的风格基线；blueprint 提供角色定位表（可选）。"""
        r = ValidationResult()

        # ── 视角合规 ──
        self._check_perspective_taboos(draft_text, source_ir.style.perspective, r)

        # ── 动态句长节奏（对照源 IR 的风格基线） ──
        self._check_rhythm_dynamic(draft_text, source_ir, r)

        # ── 全局 AI 腔黑名单 ──
        self._check_ai_cliches(draft_text, r)

        # ── n-gram 查重（防洗稿） ──
        self._check_ngram_dedup(draft_text, source_ir.original_text, r)

        # ── 引号提示（规则 #6 辅助） ──
        self._check_quotation_marks(draft_text, r)

        # ── 原帖表面母题禁词（防同义词洗场景） ──
        self._check_surface_motifs(draft_text, source_ir, r)

        # ── 角色身份锚定 + 粒子图编译（需要 blueprint） ──
        if blueprint is not None:
            self._check_entity_anchors(draft_text, blueprint, r)
            self._check_particle_graph(draft_text, source_ir, blueprint, r)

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
        """必填字段非空约束"""
        if not ir.ir_id:
            r.add_error("ir_id 不能为空")
        if not ir.original_text:
            r.add_error("original_text 不能为空（必须由程序从源文件注入）")
        if not ir.topic:
            r.add_error("topic 不能为空")
        if not ir.beat_sheet:
            r.add_error("beat_sheet 不能为空（至少 1 拍）")
        if not ir.state_graph:
            r.add_error("state_graph 不能为空（至少 1 个状态转移）")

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

        if not ir.style.perspective:
            r.add_error("style.perspective 不能为空")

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

    def _check_rhythm_dynamic(self, draft_text: str, source_ir, r: ValidationResult):
        """改编稿节奏校验：对照源 IR 的 StyleFingerprint 做动态阈值。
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
                r.add_error(
                    f"改编稿平均句长（{draft_avg:.0f}字）与源帖（{src_avg:.0f}字）"
                    f"偏差 {ratio:.1f}x，超出 ±{avg_err:.1f}x 硬上限，节奏严重失焦——打回重写"
                )
            elif ratio > avg_warn or ratio < (1 / avg_warn):
                r.add_warning(
                    f"改编稿平均句长（{draft_avg:.0f}字）与源帖（{src_avg:.0f}字）"
                    f"偏差 {ratio:.1f}x，超出 ±{avg_warn:.1f}x 浮动区间"
                )

        # 极端句长
        if draft_max > src_max * max_err and draft_max > 80:
            r.add_error(
                f"改编稿最长句（{draft_max}字）远超源帖最长句（{src_max}字，{max_err:.1f}x+），"
                f"单句信息过载——打回重写"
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