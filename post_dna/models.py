"""
post_dna.models — 帖子 DNA 完整数据模型

严格按照「全要素逻辑规则」三层体系设计：
  Layer 1: 全局元数据 — topic / viral_drivers / engine_and_fuel / narrative_guardrails
  Layer 2: 句-词编码 — 每句一个 SentenceSlot，内嵌类型化 SlotValue
  Layer 3: 关系图谱 — CorefEdge / ProgressionEdge / EchoEdge

每个具体意象都不是装饰词，而是由「角色属性/空间属性/行为动作」共同推导出的
一组心理张力与传播收益。替换时破坏推导链 = 传播降级。
"""

from __future__ import annotations

import json
import yaml
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


# ═══════════════════════════════════════════════════════════════════════════════
# Layer 1: 全局元数据
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ViralDriver:
    """爆款抓人三要素"""
    ambiguity_gap: str = ""
    shock_contrast: str = ""
    comment_trigger: str = ""
    rhythm: str = ""             # 整体节奏：递进悬念式 / 三段式 / 反转式 / 日常流 / 快切
    hook_type: str = ""          # 钩子分类枚举：认知上限发问 / 反常识 / 痛点反问 / 冲突悬念 / 情绪共鸣 / 身份代入

    @classmethod
    def from_dict(cls, d: dict) -> "ViralDriver":
        return cls(
            ambiguity_gap=d.get("ambiguity_gap", ""),
            shock_contrast=d.get("shock_contrast", ""),
            comment_trigger=d.get("comment_trigger", ""),
            rhythm=d.get("rhythm", ""),
            hook_type=d.get("hook_type", ""),
        )


@dataclass
class RelationStructure:
    """关系结构维度：接触的必然性、退出成本、身份边界"""
    mediated_by: str = ""          # 接触由谁/什么安排促成（如：女儿的舞蹈课 / 工作分组 / 无中介）
    necessity: str = ""            # 结构必然 | 习惯形成 | 自愿选择
    exit_cost: str = ""            # 断联要打破什么既有安排、成本高低
    identity_boundary: str = ""    # 双方各自的身份边界（如：已婚父亲 / 师长 / 上下级）

    @classmethod
    def from_dict(cls, d: dict) -> "RelationStructure":
        if not d:
            return cls()
        return cls(
            mediated_by=d.get("mediated_by", ""),
            necessity=d.get("necessity", ""),
            exit_cost=d.get("exit_cost", ""),
            identity_boundary=d.get("identity_boundary", ""),
        )

    def to_dict(self) -> dict:
        return {
            "mediated_by": self.mediated_by,
            "necessity": self.necessity,
            "exit_cost": self.exit_cost,
            "identity_boundary": self.identity_boundary,
        }

    def is_empty(self) -> bool:
        return not any([self.mediated_by, self.necessity,
                        self.exit_cost, self.identity_boundary])


@dataclass
class ActionMechanics:
    """动作力学参数：断联范围、即时反应前提、成本承担者"""
    cutoff_scope: str = ""         # 渠道级 | 关系级（仅断联类动作）
    preconditions: str = ""        # 共在场 / 短距离 / 同一时刻（仅即时反应类）
    cost_bearer: str = ""          # 成本落在谁身上、落在哪条渠道
    departing_party: str = ""      # ★ 离开方是谁（如：她(客方)），仅即时反应类
    space_ownership: str = ""      # ★ 离开的是谁控制的空间（如：他的车）

    @classmethod
    def from_dict(cls, d: dict) -> "ActionMechanics":
        if not d:
            return cls()
        return cls(
            cutoff_scope=d.get("cutoff_scope", ""),
            preconditions=d.get("preconditions", ""),
            cost_bearer=d.get("cost_bearer", ""),
            departing_party=d.get("departing_party", ""),
            space_ownership=d.get("space_ownership", ""),
        )

    def to_dict(self) -> dict:
        return {
            "cutoff_scope": self.cutoff_scope,
            "preconditions": self.preconditions,
            "cost_bearer": self.cost_bearer,
            "departing_party": self.departing_party,
            "space_ownership": self.space_ownership,
        }

    def is_empty(self) -> bool:
        return not any([self.cutoff_scope, self.preconditions, self.cost_bearer,
                        self.departing_party, self.space_ownership])


@dataclass
class FuelFactor:
    """燃料要素：具体意象 → 推导含义 → 替换风险"""
    factor_name: str = ""
    concrete_value: str = ""
    implied_meaning: str = ""
    replace_risk: str = ""
    relation_structure: RelationStructure | None = None  # ★ 仅「身份与关系」类要素填写
    action_mechanics: ActionMechanics | None = None       # ★ 仅动作类要素（断联/即时反应）填写

    @classmethod
    def from_dict(cls, d: dict) -> "FuelFactor":
        return cls(
            factor_name=d.get("factor_name", ""),
            concrete_value=d.get("concrete_value", ""),
            implied_meaning=d.get("implied_meaning", ""),
            replace_risk=d.get("replace_risk", ""),
            relation_structure=RelationStructure.from_dict(d.get("relation_structure", {})),
            action_mechanics=ActionMechanics.from_dict(d.get("action_mechanics", {})),
        )


@dataclass
class EngineAndFuel:
    """发动机与燃料体系"""
    engine: str = ""                          # 情节进程描述（自由文本）
    engine_type: str = ""                     # ★ 发动机枚举：越界暗示 | 权力反转 | 善意被误解 | 身份错位 | 延迟顿悟
    core_implication: str = ""                # ★ 心理发动机：读者为什么被抓住
    fuel_factors: list[FuelFactor] = field(default_factory=list)
    trust_signals: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "EngineAndFuel":
        return cls(
            engine=d.get("engine", ""),
            engine_type=d.get("engine_type", ""),
            core_implication=d.get("core_implication", ""),
            fuel_factors=[FuelFactor.from_dict(f) for f in d.get("fuel_factors", [])],
            trust_signals=d.get("trust_signals", []),
        )


@dataclass
class NarrativeGuardrail:
    """叙事红线"""
    perspective_mode: str = "third_party_hearsay"
    no_spoilers: bool = True
    style: str = "克制、简短、留白、不替读者下定论"
    downgrade_spoilers: list[str] = field(default_factory=list)
    downgrade_moral_closers: list[str] = field(default_factory=list)
    downgrade_official_openers: list[str] = field(default_factory=list)
    element_patterns: dict = field(default_factory=dict)
    hearsay_markers: list[str] = field(default_factory=list)
    gender_locks: dict = field(default_factory=dict)  # ★ {template_pronoun, rel_default_gender, conflict}

    @classmethod
    def from_dict(cls, d: dict) -> "NarrativeGuardrail":
        return cls(
            perspective_mode=d.get("perspective_mode", "third_party_hearsay"),
            no_spoilers=d.get("no_spoilers", True),
            style=d.get("style", "克制、简短、留白、不替读者下定论"),
            downgrade_spoilers=d.get("downgrade_spoilers", []),
            downgrade_moral_closers=d.get("downgrade_moral_closers", []),
            downgrade_official_openers=d.get("downgrade_official_openers", []),
            element_patterns=d.get("element_patterns", {}),
            hearsay_markers=d.get("hearsay_markers", []),
            gender_locks=d.get("gender_locks", {}),
        )


# ═══════════════════════════════════════════════════════════════════════════════
# 工具：$变量 语法展开
# ═══════════════════════════════════════════════════════════════════════════════

import re as _re


def _expand_dollar_vars(
    template: str,
    slots: dict[str, "SlotValue"],
    overrides: dict[str, str] | None = None,
) -> str:
    """展开 {$name=value} 和 {$name} 语法为实际值。"""
    def _replacer(m: _re.Match) -> str:
        name = m.group(1).lower()
        value_def = m.group(2)
        if overrides and name in overrides:
            return overrides[name]
        for code, sv in slots.items():
            if code.lower() == name:
                return overrides.get(code, sv.value) if overrides else sv.value
        if value_def is not None:
            return value_def
        return m.group(0)
    return _re.sub(r'\{\$(\w+)(?:=([^}]+))?\}', _replacer, template)


@dataclass
class KindRegistryEntry:
    """一个 kind 类型的元数据：标签 + 颜色"""
    kind: str = ""
    label: str = ""           # 中文词性标注，如 "名词·主体"
    color: str = ""           # tailwind 颜色 class，如 "bg-rose-500/20 text-rose-300 border-rose-500/30"
    description: str = ""     # 可选说明

    @classmethod
    def from_dict(cls, d: dict) -> "KindRegistryEntry":
        if isinstance(d, str):
            return cls(kind="", label=d)
        return cls(
            kind=d.get("kind", ""),
            label=d.get("label", ""),
            color=d.get("color", ""),
            description=d.get("description", ""),
        )
# ═══════════════════════════════════════════════════════════════════════════════
# ★ 变量级三问 (Issue #9) — 拆解侧每个槽位变量为什么是它
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class VariableThreeQuestions:
    """拆解侧：每个槽位变量为什么是它——三问落字段，让改编有据可依"""
    chosen_because: str = ""           # 为什么是这个值（在推导链里承担什么、为什么选它）
    alternatives_fail_because: str = "" # 换其他典型值为什么不行（逐个或分类说明失败原因）
    effect: str = ""                    # 这个值产生的读者推导/效果（要素级 implied_meaning 下沉到变量级）

    @classmethod
    def from_dict(cls, d: dict) -> "VariableThreeQuestions":
        if not d:
            return cls()
        return cls(
            chosen_because=d.get("chosen_because", ""),
            alternatives_fail_because=d.get("alternatives_fail_because", ""),
            effect=d.get("effect", ""),
        )

    def is_complete(self) -> bool:
        return bool(self.chosen_because and self.alternatives_fail_because and self.effect)

    def to_dict(self) -> dict:
        return {
            "chosen_because": self.chosen_because,
            "alternatives_fail_because": self.alternatives_fail_because,
            "effect": self.effect,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# ★ FactorEquivalent：题材包侧逐要素等价条目 (Issue #9)
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class FactorEquivalent:
    """燃料要素在新题材中的等价项"""
    factor_name: str = ""              # 对应 DNA 的 fuel_factor.factor_name
    bundle_value: str = ""             # 新题材中承担该要素的值
    derivation: str = ""               # 该值在新题材里如何产生与原帖同构的读者推导
    # ★ 变量级三问（题材包侧的替换值也必须答三问）
    chosen_because: str = ""
    alternatives_fail_because: str = ""
    effect: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "FactorEquivalent":
        if not d:
            return cls()
        return cls(
            factor_name=d.get("factor_name", ""),
            bundle_value=d.get("bundle_value", ""),
            derivation=d.get("derivation", ""),
            chosen_because=d.get("chosen_because", ""),
            alternatives_fail_because=d.get("alternatives_fail_because", ""),
            effect=d.get("effect", ""),
        )

    def to_dict(self) -> dict:
        return {
            "factor_name": self.factor_name,
            "bundle_value": self.bundle_value,
            "derivation": self.derivation,
            "chosen_because": self.chosen_because,
            "alternatives_fail_because": self.alternatives_fail_because,
            "effect": self.effect,
        }

    def is_complete(self) -> bool:
        return bool(self.factor_name and self.bundle_value and self.derivation)


# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class SlotValue:
    """槽位值：名称 + 备选池 + 约束说明 + 变量级三问 + 短称"""
    slot_code: str             # e.g. "SUBJ_01", "PROP_01"
    value: str                 # 当前填充值
    alternatives: list[str] = field(default_factory=list)   # 可替换的备选值
    constraint: str = ""       # 语义约束说明（人读，校验器用）
    # ★ 变量级三问 (Issue #9)
    three_questions: VariableThreeQuestions | None = None
    # ★ 显式短称 (Issue #10)：参与共指链的槽位填写自然短称，替代机械切尾
    short_form: str = ""

    @classmethod
    def from_dict(cls, code: str, d: dict | str) -> "SlotValue":
        if isinstance(d, str):
            return cls(slot_code=code, value=d)
        tq = VariableThreeQuestions.from_dict(d.get("three_questions", {}))
        return cls(
            slot_code=code,
            value=d.get("value", d) if isinstance(d, dict) else str(d),
            alternatives=d.get("alternatives", []) if isinstance(d, dict) else [],
            constraint=d.get("constraint", "") if isinstance(d, dict) else "",
            three_questions=tq,
            short_form=d.get("short_form", "") if isinstance(d, dict) else "",
        )


@dataclass
class AlignmentSpan:
    """一个变量的精确原文切片：原文中哪几个字 = 这个变量"""
    variable: str              # 变量名，如 "SUBJ_01"
    span: str                  # 原文片段，如 "人"
    kind: str = ""             # 变量类型：entity / state / token_item / ...
    lock: str = ""             # 约束说明：如 "泛化主体" / "转述隔离当事人"
    granularity: str = ""      # 粒度：词 / 词组 / 短语 / 句子——这个变量在原文中占多大
    info_gain: str = ""        # 信息增量：这个变量给故事贡献了什么新信息

    @classmethod
    def from_dict(cls, var: str, d: dict) -> "AlignmentSpan":
        if isinstance(d, str):
            return cls(variable=var, span=d)
        return cls(
            variable=var,
            span=d.get("span", ""),
            kind=d.get("kind", ""),
            lock=d.get("lock", ""),
            granularity=d.get("granularity", ""),
            info_gain=d.get("info_gain", ""),
        )


@dataclass
class SentenceSlot:
    """一句帖子的完整编码"""
    id: str                              # S01, S02, ...
    role: str                            # 叙事功能：悬念钩子/身份铺垫/异常信号/冲突拐点/延迟回收
    hook_type: str                       # 钩子类型：认知上限发问/转述降维/留物失联/反常否认/跨年顿悟
    template: str                        # 带 {SLOT_CODE} 占位符的模板
    slots: dict[str, SlotValue] = field(default_factory=dict)   # code → SlotValue
    emotional_function: str = ""         # 每句触发读者的情绪：自我投射/道德警觉/遗憾感/困惑震惊/怅然余味
    echo_targets: list[str] = field(default_factory=list)        # 呼应哪些句子
    # ---- 双向对齐层 ----
    raw: str = ""                        # 原帖原文（原始文本，一字不差）
    align: dict[str, AlignmentSpan] = field(default_factory=dict)   # 变量名 → 原文切片

    def fill_template(self) -> str:
        """用 slots 的值填充 template，返回完整句子"""
        result = self.template
        # 1. 先处理 {$name=value} → 值（定义）
        result = _expand_dollar_vars(result, self.slots)
        # 2. 再处理 {SLOT_CODE} → 值（兼容旧语法）
        for code, sv in self.slots.items():
            result = result.replace(f"{{{code}}}", sv.value)
        return result

    def fill_with(self, overrides: dict[str, str]) -> str:
        """用指定覆盖值填充（用于生成变体）"""
        result = self.template
        # 1. 先处理 {$name=value} 和 {$name}
        result = _expand_dollar_vars(result, {
            k: SlotValue(slot_code=k, value=v)
            for k, v in overrides.items()
        }, overrides)
        # 2. 再处理 {SLOT_CODE}
        for code, sv in self.slots.items():
            val = overrides.get(code, sv.value)
            result = result.replace(f"{{{code}}}", val)
        # 3. 残留的 {$name} 未覆盖 → 用 slots 值
        result = _expand_dollar_vars(result, self.slots, overrides)
        return result

    def verify_alignment(self) -> tuple[bool, str]:
        """
        还原自检 (Round-trip Check)：
          把 code 中每个 {变量} 替换为 align[变量].span，
          拼起来后必须逐字等于 raw。
        返回 (通过, 差异说明)。
        """
        import re
        if not self.raw:
            return True, "无 raw 原文，跳过"

        reconstructed = self.template
        for var, span in self.align.items():
            reconstructed = reconstructed.replace(f"{{{var}}}", span.span)

        if reconstructed == self.raw:
            return True, "✅ 还原一致"

        # 找出差异位置
        diff = []
        for i, (a, b) in enumerate(zip(self.raw, reconstructed)):
            if a != b:
                diff.append(f"  位置 {i}: raw='{a}' vs code还原='{b}'")
        min_len = min(len(self.raw), len(reconstructed))
        if len(self.raw) > min_len:
            diff.append(f"  raw 多出: '{self.raw[min_len:]}'")
        if len(reconstructed) > min_len:
            diff.append(f"  code还原多出: '{reconstructed[min_len:]}'")
        return False, "❌ 不一致:\n" + "\n".join(diff[:5])

    def verify_placeholders(self) -> tuple[bool, str]:
        """
        占位符闭环检查 (Placeholder Check)：
          code 中的 {xxx} 集合 == align 的键集合（不多不少）。
        """
        import re
        in_code = set(re.findall(r"\{(\w+)\}", self.template))
        in_align = set(self.align.keys())
        extra_in_code = in_code - in_align
        extra_in_align = in_align - in_code
        if not extra_in_code and not extra_in_align:
            return True, "✅ 占位符闭环一致"
        msgs = []
        if extra_in_code:
            msgs.append(f"code 中有但 align 中没有: {extra_in_code}")
        if extra_in_align:
            msgs.append(f"align 中有但 code 中没有: {extra_in_align}")
        return False, "❌ 占位符不一致: " + "; ".join(msgs)

    @classmethod
    def from_dict(cls, d: dict) -> "SentenceSlot":
        slots_raw = d.get("slots", {})
        slots = {
            code: SlotValue.from_dict(code, v)
            for code, v in slots_raw.items()
        }
        align_raw = d.get("align", {})
        align = {
            var: AlignmentSpan.from_dict(var, v)
            for var, v in align_raw.items()
        }
        return cls(
            id=d.get("id", ""),
            role=d.get("role", ""),
            hook_type=d.get("hook_type", ""),
            template=d.get("template", ""),
            slots=slots,
            emotional_function=d.get("emotional_function", ""),
            echo_targets=d.get("echo_targets", []),
            raw=d.get("raw", ""),
            align=align,
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Layer 3: 关系图谱
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class CorefEdge:
    """共指绑定边：同一实体在不同句中的槽位必须语义一致"""
    entity_name: str              # 实体名：如 "信物-围巾"
    slot_paths: list[str]         # ["S03.PROP_01", "S04.PROP_01", "S05.PROP_01"]
    shorten_from: str = ""        # 全称槽位路径，其他短称槽位自动从全称截取末词
                                  # 如 S03.PROP_01 = "米白色围巾" → 短称 = "围巾"

    def short_form(self, full_value: str) -> str:
        """从全称提取短称。策略从 gate_rules.yaml 读取。"""
        try:
            from post_dna.paths import CONFIG_DIR
            import yaml
            rules = yaml.safe_load((CONFIG_DIR / "gate_rules.yaml").read_text(encoding="utf-8"))
            sf = rules.get("short_form", {})
            strategy = sf.get("strategy", "last_n_chinese_chars")
            n = sf.get("n_chars", 2)
        except Exception:
            strategy = "last_n_chinese_chars"
            n = 2

        if strategy == "none":
            return full_value
        if strategy == "full_value":
            return full_value
        # default: last_n_chinese_chars
        chars = _re.findall(r"[\u4e00-\u9fff]", full_value)
        if len(chars) >= n:
            return "".join(chars[-n:])
        stripped = full_value.strip()
        return stripped[-n:] if len(stripped) >= n else stripped

    @classmethod
    def from_dict(cls, d: dict) -> "CorefEdge":
        return cls(
            entity_name=d.get("entity_name", ""),
            slot_paths=d.get("slot_paths", []),
            shorten_from=d.get("shorten_from", ""),
        )


@dataclass
class ProgressionEdge:
    """因果递进边：相邻句之间的张力递进关系"""
    from_sentence: str
    to_sentence: str
    function: str                 # 这步递进完成了什么功能

    @classmethod
    def from_dict(cls, d: dict) -> "ProgressionEdge":
        return cls(
            from_sentence=d.get("from_sentence", ""),
            to_sentence=d.get("to_sentence", ""),
            function=d.get("function", ""),
        )


@dataclass
class EchoEdge:
    """前后呼应边：明确哪句回收哪句的伏笔"""
    source_sentence: str          # 埋下伏笔的句子
    target_sentence: str          # 回收伏笔的句子
    echo_slot: str                # 具体回收的槽位
    description: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "EchoEdge":
        return cls(
            source_sentence=d.get("source_sentence", ""),
            target_sentence=d.get("target_sentence", ""),
            echo_slot=d.get("echo_slot", ""),
            description=d.get("description", ""),
        )


@dataclass
class RelationGraph:
    """三层关系图谱"""
    coref_edges: list[CorefEdge] = field(default_factory=list)
    progression_edges: list[ProgressionEdge] = field(default_factory=list)
    echo_edges: list[EchoEdge] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "RelationGraph":
        return cls(
            coref_edges=[CorefEdge.from_dict(e) for e in d.get("coref_edges", [])],
            progression_edges=[ProgressionEdge.from_dict(e) for e in d.get("progression_edges", [])],
            echo_edges=[EchoEdge.from_dict(e) for e in d.get("echo_edges", [])],
        )


# ═══════════════════════════════════════════════════════════════════════════════
# ThemeBundle：一组融洽的题材替换
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class SceneSystem:
    """场景系统——场景作为一等变量"""
    contact_space: str = ""
    contact_mode: str = ""
    token_resting_place: str = ""
    rediscovery_trigger: str = ""
    space_ownership: str = ""       # ★ 信物滞留空间归属：他方空间 | 她方空间 | 公共空间
    custody_path: str = ""          # ★ 信物从遗落到回收的托管路径（如：后排→他清理自己的车→翻出）

    @classmethod
    def from_dict(cls, d: dict) -> "SceneSystem":
        if not d:
            return cls()
        return cls(
            contact_space=d.get("contact_space", ""),
            contact_mode=d.get("contact_mode", ""),
            token_resting_place=d.get("token_resting_place", ""),
            rediscovery_trigger=d.get("rediscovery_trigger", ""),
            space_ownership=d.get("space_ownership", ""),
            custody_path=d.get("custody_path", ""),
        )


@dataclass
class ThemeBundle:
    """一组融洽的题材替换 —— 所有槽位一起切，保持心理推导链完整"""
    name: str = ""                                    # 题材名，如 "健身教练·手表"
    description: str = ""                             # 一句话说明
    psychological_core: str = ""                      # 这组替换如何保持心理发动机等效
    tension_level: str = "variant"                    # original | variant | weaker
    slots: dict[str, dict[str, str]] = field(default_factory=dict)  # {S01: {SUBJ_01: "男人", ...}, S02: {...}}
    self_consistency: list[str] = field(default_factory=list)
    from_engine: str = ""
    scene_system: dict = field(default_factory=dict)    # ★ 题材包自己的场景

    # ★ Issue #9: 题材包逐字段镜像 DNA 结构
    relation_structure: RelationStructure | None = None       # 与 DNA 同四键（mediated_by/necessity/exit_cost/identity_boundary）
    mediator_type: str = ""                                    # person | institution | contract | habit
    factor_equivalents: list[FactorEquivalent] = field(default_factory=list)  # 逐 fuel_factor 等价条目
    token_provenance: str = ""                                 # 信物归属强度声明

    @classmethod
    def from_dict(cls, d: dict) -> "ThemeBundle":
        return cls(
            name=d.get("name", ""),
            description=d.get("description", ""),
            psychological_core=d.get("psychological_core", ""),
            tension_level=d.get("tension_level", "variant"),
            slots=d.get("slots", {}),
            self_consistency=d.get("self_consistency", []),
            from_engine=d.get("from_engine", ""),
            scene_system=d.get("scene_system", {}),
            relation_structure=RelationStructure.from_dict(d.get("relation_structure", {})),
            mediator_type=d.get("mediator_type", ""),
            factor_equivalents=[FactorEquivalent.from_dict(fe) for fe in d.get("factor_equivalents", [])],
            token_provenance=d.get("token_provenance", ""),
        )


# ═══════════════════════════════════════════════════════════════════════════════
# 顶层 PostDNA
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class PostDNA:
    """一条爆款帖子的完整 DNA"""
    dna_id: str = ""
    original_text: str = ""
    topic: str = ""
    viral_drivers: ViralDriver = field(default_factory=ViralDriver)
    engine_and_fuel: EngineAndFuel = field(default_factory=EngineAndFuel)
    narrative_guardrails: NarrativeGuardrail = field(default_factory=NarrativeGuardrail)
    sentences: list[SentenceSlot] = field(default_factory=list)
    relation_graph: RelationGraph = field(default_factory=RelationGraph)
    kind_registry: dict[str, dict] = field(default_factory=dict)
    theme_bundles: list[ThemeBundle] = field(default_factory=list)  # ★ 题材包袱
    scene_system: SceneSystem = field(default_factory=SceneSystem)   # ★ 场景一等变量

    # ---- 序列化 ----

    def to_dict(self) -> dict:
        """导出为字典（与用户的 JSON Schema 对齐）"""
        return {
            "dna_id": self.dna_id,
            "original_text": self.original_text,
            "topic": self.topic,
            "viral_drivers": {
                "ambiguity_gap": self.viral_drivers.ambiguity_gap,
                "shock_contrast": self.viral_drivers.shock_contrast,
                "comment_trigger": self.viral_drivers.comment_trigger,
                "rhythm": self.viral_drivers.rhythm,
                "hook_type": self.viral_drivers.hook_type,
            },
            "engine_and_fuel": {
                "engine": self.engine_and_fuel.engine,
                "engine_type": self.engine_and_fuel.engine_type,
                "core_implication": self.engine_and_fuel.core_implication,
                "fuel_factors": [
                    {
                        "factor_name": f.factor_name,
                        "concrete_value": f.concrete_value,
                        "implied_meaning": f.implied_meaning,
                        "replace_risk": f.replace_risk,
                        "relation_structure": (
                            f.relation_structure.to_dict()
                            if f.relation_structure and not f.relation_structure.is_empty()
                            else None
                        ),
                        "action_mechanics": (
                            f.action_mechanics.to_dict()
                            if f.action_mechanics and not f.action_mechanics.is_empty()
                            else None
                        ),
                    }
                    for f in self.engine_and_fuel.fuel_factors
                ],
                "trust_signals": self.engine_and_fuel.trust_signals,
            },
            "narrative_guardrails": {
                "perspective_mode": self.narrative_guardrails.perspective_mode,
                "no_spoilers": self.narrative_guardrails.no_spoilers,
                "style": self.narrative_guardrails.style,
                "downgrade_spoilers": self.narrative_guardrails.downgrade_spoilers,
                "downgrade_moral_closers": self.narrative_guardrails.downgrade_moral_closers,
                "downgrade_official_openers": self.narrative_guardrails.downgrade_official_openers,
                "hearsay_markers": self.narrative_guardrails.hearsay_markers,
                "element_patterns": self.narrative_guardrails.element_patterns,
                "gender_locks": self.narrative_guardrails.gender_locks,
            },
            "sentences": [
                {
                    "id": s.id,
                    "role": s.role,
                    "hook_type": s.hook_type,
                    "emotional_function": s.emotional_function,
                    "raw": s.raw,
                    "template": s.template,
                    "slots": {
                        code: {
                            "value": sv.value,
                            "alternatives": sv.alternatives,
                            "constraint": sv.constraint,
                            "short_form": sv.short_form,
                            "three_questions": sv.three_questions.to_dict() if sv.three_questions else None,
                        }
                        for code, sv in s.slots.items()
                    },
                    "align": {
                        var: {
                            "span": a.span, "kind": a.kind, "lock": a.lock,
                            "granularity": a.granularity, "info_gain": a.info_gain,
                        }
                        for var, a in s.align.items()
                    } if s.align else {},
                    "echo_targets": s.echo_targets,
                }
                for s in self.sentences
            ],
            "relation_graph": {
                "coref_edges": [
                    {"entity_name": e.entity_name, "slot_paths": e.slot_paths,
                     "shorten_from": e.shorten_from}
                    for e in self.relation_graph.coref_edges
                ],
                "progression_edges": [
                    {"from_sentence": e.from_sentence, "to_sentence": e.to_sentence, "function": e.function}
                    for e in self.relation_graph.progression_edges
                ],
                "echo_edges": [
                    {"source_sentence": e.source_sentence, "target_sentence": e.target_sentence,
                     "echo_slot": e.echo_slot, "description": e.description}
                    for e in self.relation_graph.echo_edges
                ],
            },
            "kind_registry": self.kind_registry,
            "scene_system": {
                "contact_space": self.scene_system.contact_space,
                "contact_mode": self.scene_system.contact_mode,
                "token_resting_place": self.scene_system.token_resting_place,
                "rediscovery_trigger": self.scene_system.rediscovery_trigger,
                "space_ownership": self.scene_system.space_ownership,
                "custody_path": self.scene_system.custody_path,
            },
            "theme_bundles": [
                {
                    "name": b.name,
                    "description": b.description,
                    "psychological_core": b.psychological_core,
                    "tension_level": b.tension_level,
                    "slots": b.slots,
                    "self_consistency": b.self_consistency,
                    "from_engine": b.from_engine,
                    "scene_system": b.scene_system,
                    # ★ Issue #9: 逐字段镜像
                    "relation_structure": b.relation_structure.to_dict() if b.relation_structure else None,
                    "mediator_type": b.mediator_type,
                    "factor_equivalents": [fe.to_dict() for fe in b.factor_equivalents],
                    "token_provenance": b.token_provenance,
                }
                for b in self.theme_bundles
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def to_yaml(self, path: Optional[Path] = None) -> str:
        """导出为 YAML；若提供 path 则写入文件"""
        yaml_str = yaml.dump(
            self.to_dict(),
            allow_unicode=True,
            default_flow_style=False,
            sort_keys=False,
            width=120,
        )
        if path:
            path.write_text(yaml_str, encoding="utf-8")
        return yaml_str

    # ---- 反序列化 ----

    @classmethod
    def from_dict(cls, d: dict) -> "PostDNA":
        return cls(
            dna_id=d.get("dna_id", ""),
            original_text=d.get("original_text", ""),
            topic=d.get("topic", ""),
            viral_drivers=ViralDriver.from_dict(d.get("viral_drivers", {})),
            engine_and_fuel=EngineAndFuel.from_dict(d.get("engine_and_fuel", {})),
            narrative_guardrails=NarrativeGuardrail.from_dict(d.get("narrative_guardrails", {})),
            sentences=[SentenceSlot.from_dict(s) for s in d.get("sentences", [])],
            relation_graph=RelationGraph.from_dict(d.get("relation_graph", {})),
            kind_registry=d.get("kind_registry", {}),
            scene_system=SceneSystem.from_dict(d.get("scene_system", {})),
            theme_bundles=[ThemeBundle.from_dict(b) for b in d.get("theme_bundles", [])],
        )

    @classmethod
    def from_json(cls, text: str) -> "PostDNA":
        return cls.from_dict(json.loads(text))

    @classmethod
    def from_yaml(cls, path: Path) -> "PostDNA":
        return cls.from_dict(yaml.safe_load(path.read_text(encoding="utf-8")))

    # ---- 查询 ----

    def get_sentence(self, sid: str) -> Optional[SentenceSlot]:
        for s in self.sentences:
            if s.id == sid:
                return s
        return None

    def get_slot(self, path: str) -> Optional[SlotValue]:
        """通过 "S03.PROP_01" 路径获取槽位值"""
        parts = path.split(".", 1)
        if len(parts) != 2:
            return None
        sent = self.get_sentence(parts[0])
        return sent.slots.get(parts[1]) if sent else None

    def get_all_coref_slots(self, entity_name: str) -> list[SlotValue]:
        """获取某共指实体的所有槽位"""
        result = []
        for edge in self.relation_graph.coref_edges:
            if edge.entity_name == entity_name:
                for path in edge.slot_paths:
                    sv = self.get_slot(path)
                    if sv:
                        result.append(sv)
        return result

    def verify_all_alignments(self) -> list[tuple[str, bool, str]]:
        """
        逐句执行还原自检 + 占位符闭环检查。
        返回 [(句子ID, 通过, 详情), ...]
        """
        results = []
        for s in self.sentences:
            ok_rt, msg_rt = s.verify_alignment()
            ok_ph, msg_ph = s.verify_placeholders()
            ok = ok_rt and ok_ph
            detail = msg_rt + "\n" + msg_ph
            results.append((s.id, ok, detail))
        return results

    def alignment_report(self) -> str:
        """生成上下对照报告，逐句展示 raw ↔ code ↔ align"""
        lines = []
        for s in self.sentences:
            lines.append(f"\n{'='*70}")
            lines.append(f"  {s.id} | {s.role}")
            lines.append(f"{'='*70}")
            lines.append(f"  raw : {s.raw}")
            lines.append(f"  code: {s.template}")
            lines.append(f"  {'─'*50}")
            for var, a in s.align.items():
                lines.append(f"  {{{var:<20s}}} → \"{a.span}\"  [{a.kind}]  {a.lock}")
            ok_rt, msg_rt = s.verify_alignment()
            ok_ph, msg_ph = s.verify_placeholders()
            lines.append(f"  {'─'*50}")
            lines.append(f"  还原自检: {msg_rt}")
            lines.append(f"  占位符:   {msg_ph}")
        return "\n".join(lines)

    # ---- 渲染 ----

    def render(self) -> str:
        """渲染完整帖子文本"""
        return "\n".join(s.fill_template() for s in self.sentences)

    def render_with_overrides(self, overrides_by_sentence: dict[str, dict[str, str]]) -> str:
        """用逐句覆盖值渲染"""
        lines = []
        for s in self.sentences:
            overrides = overrides_by_sentence.get(s.id, {})
            lines.append(s.fill_with(overrides))
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# 生成结果
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class GeneratedPost:
    """一条生成的新帖 + 校验结果"""
    index: int
    text: str
    overrides_used: dict[str, dict[str, str]]
    validation: Optional[Any] = None   # ValidationResult


# ═══════════════════════════════════════════════════════════════════════════════
# 通用叙事中间表示 (Narrative IR) — 阶段 B
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class BeatEntry:
    """单个叙事节拍：表层事实 + 隐含推导 + 信息落差"""
    id: str                              # B01, B02, ...
    exact_quote: str                     # 原文原句锚点（游标递增校验）
    surface_fact: str                    # 读者看到了什么（客观事实层）
    implied_derivation: str              # 读者脑补了什么（推导层）
    info_drop: str                       # 悬念/反转/情绪落差
    keep_implicit: bool = True           # 改编时此推导严禁说破
    role: str = ""                       # 节拍叙事功能
    emotional_function: str = ""         # 触发读者的情绪

    @classmethod
    def from_dict(cls, d: dict) -> "BeatEntry":
        return cls(
            id=d.get("id", ""),
            exact_quote=d.get("exact_quote", ""),
            surface_fact=d.get("surface_fact", ""),
            implied_derivation=d.get("implied_derivation", ""),
            info_drop=d.get("info_drop", ""),
            keep_implicit=d.get("keep_implicit", True),
            role=d.get("role", ""),
            emotional_function=d.get("emotional_function", ""),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "exact_quote": self.exact_quote,
            "surface_fact": self.surface_fact,
            "implied_derivation": self.implied_derivation,
            "info_drop": self.info_drop,
            "keep_implicit": self.keep_implicit,
            "role": self.role,
            "emotional_function": self.emotional_function,
        }


@dataclass
class EntityStateTransition:
    """实体状态转移：通用 (实体, 初始状态, 触发动作, 结果状态, 约束, 证据) 六元组"""
    entity: str                          # 实体名称
    from_state: str                      # 初始状态
    trigger_action: str                  # 触发动作
    to_state: str                        # 结果状态
    constraint: str                      # 为什么不可逆/有冲击力
    evidence_quotes: list[str] = field(default_factory=list)  # 锚点（≥1 条，跨句分布时多条）

    @classmethod
    def from_dict(cls, d: dict) -> "EntityStateTransition":
        return cls(
            entity=d.get("entity", ""),
            from_state=d.get("from_state", ""),
            trigger_action=d.get("trigger_action", ""),
            to_state=d.get("to_state", ""),
            constraint=d.get("constraint", ""),
            evidence_quotes=d.get("evidence_quotes", []),
        )

    def to_dict(self) -> dict:
        return {
            "entity": self.entity,
            "from_state": self.from_state,
            "trigger_action": self.trigger_action,
            "to_state": self.to_state,
            "constraint": self.constraint,
            "evidence_quotes": self.evidence_quotes,
        }


@dataclass
class StyleFingerprint:
    """文风指纹：可量化、可复刻的表面特征"""
    perspective: str = ""                # first_person | third_party_hearsay | direct_narration
    narrator_shield: str | None = None   # 转述外壳词
    avg_sentence_chars: float = 0.0      # ★ 程序从 original_text 自动计算
    sentence_lengths: list[int] = field(default_factory=list)  # ★ 程序自动计算
    punctuation_profile: str = ""        # ★ 程序自动计算
    register: str = ""                   # colloquial | formal | journal | hybrid
    opener_pattern: str = ""             # 抽象句式结构，严禁抄录原帖字句
    closer_pattern: str = ""             # 抽象句式结构

    @classmethod
    def from_dict(cls, d: dict) -> "StyleFingerprint":
        return cls(
            perspective=d.get("perspective", ""),
            narrator_shield=d.get("narrator_shield"),
            avg_sentence_chars=d.get("avg_sentence_chars", 0.0),
            sentence_lengths=d.get("sentence_lengths", []),
            punctuation_profile=d.get("punctuation_profile", ""),
            register=d.get("register", ""),
            opener_pattern=d.get("opener_pattern", ""),
            closer_pattern=d.get("closer_pattern", ""),
        )

    def to_dict(self) -> dict:
        return {
            "perspective": self.perspective,
            "narrator_shield": self.narrator_shield,
            "avg_sentence_chars": self.avg_sentence_chars,
            "sentence_lengths": self.sentence_lengths,
            "punctuation_profile": self.punctuation_profile,
            "register": self.register,
            "opener_pattern": self.opener_pattern,
            "closer_pattern": self.closer_pattern,
        }

    @staticmethod
    def _punctuation_thresholds() -> dict:
        """从 gate_rules.yaml 读取标点特征分类阈值。配置缺失直接报错。"""
        from post_dna.paths import CONFIG_DIR
        rules = yaml.safe_load((CONFIG_DIR / "gate_rules.yaml").read_text(encoding="utf-8"))
        th = rules.get("style_fingerprint", {}).get("punctuation")
        if not th:
            raise KeyError(
                "gate_rules.yaml 缺少 style_fingerprint.punctuation —— "
                "标点阈值必须外置，不在代码里写死"
            )
        return th

    @staticmethod
    def compute_from_text(text: str) -> dict:
        """从 original_text 自动计算可量化维度。拆解阶段不应手填这些字段。"""
        lines = [ln.strip() for ln in text.strip().split("\n") if ln.strip()]
        lengths = [len(ln) for ln in lines]
        avg = sum(lengths) / len(lengths) if lengths else 0.0

        # 标点特征（阈值从 gate_rules.yaml 的 style_fingerprint.punctuation 读取）
        th = StyleFingerprint._punctuation_thresholds()
        total = len(text)
        if total == 0:
            profile = "unknown"
        else:
            periods = text.count("。") + text.count(".")
            commas = text.count("，") + text.count(",") + text.count("、")
            semicolons = text.count("；") + text.count(";")
            if periods / max(total, 1) > th["period_heavy"]:
                profile = "period_heavy"
            elif semicolons / max(total, 1) > th["semicolon_chain"]:
                profile = "semicolon_chain"
            elif commas / max(total, 1) > th["comma_dense"]:
                profile = "comma_dense"
            else:
                profile = "mixed"

        return {
            "sentence_lengths": lengths,
            "avg_sentence_chars": round(avg, 1),
            "punctuation_profile": profile,
        }


@dataclass
class EntityCard:
    """角色定位卡：谁是谁、在新叙事里是否自解释。

    解决的问题：高语境称谓（男友/嫂子）自带关系坐标，换成低语境昵称
    （王哥/琳姐）后关系信息归零，读者不知道这人是谁、凭什么介入。
    intro_anchor 强制规定该角色首次出场时必须附带的身份交代短语。
    """
    name: str = ""                      # 称谓，如「嫂子」「王哥」
    structural_role: str = ""           # 抽象叙事位阶：镜像前辈 | 系统引入者 | 权威者 | 信物传递者
    relation_to_protagonist: str = ""   # ★ 制度/轨道绑定关系，不能只写泛称
    #   反例（不足）：「同事」「领导」「比我早几年入局」
    #   正例（充分）：「主角进入该系统后的未来镜像位——她的今天即我的明天」
    #                「掌握我录用决定权的人，我能否入局由他单方面决定」
    track_binding: str = ""             # ★ 绑定类型枚举：
    #   same_track          同一条不可逆轨道（她的今天=我的明天）
    #   power_subordinate   单向权力从属（他决定我能否入局）
    #   interest_symbiosis  利益共生（拆伙即双方受损）
    #   none                无制度性绑定（仅偶发交集）
    intro_anchor: str = ""              # 首次出场的身份锚定短语；称谓自身自解释时可留空
    # 例：'带了五年项目的老员工琳姐' —— 正文必须原样出现该短语

    TRACK_BINDINGS = ("same_track", "power_subordinate", "interest_symbiosis", "none")

    @classmethod
    def from_dict(cls, d: dict) -> "EntityCard":
        if not d:
            return cls()
        return cls(
            name=d.get("name", ""),
            structural_role=d.get("structural_role", ""),
            relation_to_protagonist=d.get("relation_to_protagonist", ""),
            track_binding=d.get("track_binding", ""),
            intro_anchor=d.get("intro_anchor", ""),
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "structural_role": self.structural_role,
            "relation_to_protagonist": self.relation_to_protagonist,
            "track_binding": self.track_binding,
            "intro_anchor": self.intro_anchor,
        }

    def is_empty(self) -> bool:
        return not any([self.name, self.structural_role,
                        self.relation_to_protagonist, self.track_binding,
                        self.intro_anchor])


@dataclass
class Particle:
    """原子功能粒子：一个在故事里不可替代的功能位。

    与「字面槽位」的区别：槽位拆的是词（车厘子/围裙/红包），
    粒子拆的是这个元素在故事里干的活（诚意证明 / 常态化压榨证据 / 契约凭证）。
    槽位导致换词洗稿；粒子允许物理世界全换，但功能与受力关系必须 1:1。
    """
    id: str = ""                  # P1, P2, ...
    surface_value: str = ""       # 原帖表层是什么（车厘子 / 嫂子 / 见面红包）
    functional_role: str = ""     # 叙事功能位（入局节点 / 诚意礼 / 镜像前辈 / 契约凭证 …）
    invariant_rule: str = ""      # 换题材时绝对不能破的硬约束
    exact_quote: str = ""         # 原文锚点

    @classmethod
    def from_dict(cls, d: dict) -> "Particle":
        if not d:
            return cls()
        return cls(
            id=d.get("id", ""),
            surface_value=d.get("surface_value", ""),
            functional_role=d.get("functional_role", ""),
            invariant_rule=d.get("invariant_rule", ""),
            exact_quote=d.get("exact_quote", ""),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "surface_value": self.surface_value,
            "functional_role": self.functional_role,
            "invariant_rule": self.invariant_rule,
            "exact_quote": self.exact_quote,
        }


@dataclass
class ParticleRelation:
    """粒子间受力边：谁对谁做了什么，为什么这条边不能断。"""
    source_id: str = ""           # 源粒子 ID，或 "protagonist" 代表主角本人
    target_id: str = ""
    relation_type: str = ""       # future_version_of | deprivation | contract_sever | comment_on
    necessity: str = ""           # 这条边为什么不能断

    RELATION_TYPES = ("future_version_of", "deprivation",
                      "contract_sever", "comment_on")

    @classmethod
    def from_dict(cls, d: dict) -> "ParticleRelation":
        if not d:
            return cls()
        return cls(
            source_id=d.get("source_id", ""),
            target_id=d.get("target_id", ""),
            relation_type=d.get("relation_type", ""),
            necessity=d.get("necessity", ""),
        )

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation_type": self.relation_type,
            "necessity": self.necessity,
        }


@dataclass
class NarrativeIR:
    """一条帖子的完整通用中间表示 — 零 engine_type 分支"""
    ir_id: str = ""
    original_text: str = ""              # ★ 必须由程序从源文件注入，不允许手抄
    topic: str = ""
    engine_tag: str = ""                 # 仅参考标签，不参与校验分派
    beat_sheet: list[BeatEntry] = field(default_factory=list)
    state_graph: list[EntityStateTransition] = field(default_factory=list)
    style: StyleFingerprint = field(default_factory=StyleFingerprint)
    entities: list[EntityCard] = field(default_factory=list)  # ★ 角色定位表（向后兼容，旧夹具为空）
    surface_motifs: list[str] = field(default_factory=list)   # ★ 原帖表面母题：物理场景/道具/特征动作词
    particles: list[Particle] = field(default_factory=list)          # ★ 原子功能粒子表
    relations: list[ParticleRelation] = field(default_factory=list)  # ★ 粒子间受力边
    # 作用：n-gram 挡不住「同义词洗场景」——把厨房/围裙/汤/喝茶逐个换成近义词，
    # 3-gram 重合率会掉到 10% 以下，但物理世界原封不动搬过来了。
    # 跨题材改编必须彻底脱离这些母题。

    @classmethod
    def from_dict(cls, d: dict) -> "NarrativeIR":
        style = StyleFingerprint.from_dict(d.get("style", {}))
        # 自动计算可量化维度
        computed = StyleFingerprint.compute_from_text(d.get("original_text", ""))
        if computed["sentence_lengths"]:
            style.sentence_lengths = computed["sentence_lengths"]
        if computed["avg_sentence_chars"]:
            style.avg_sentence_chars = computed["avg_sentence_chars"]
        if computed["punctuation_profile"]:
            style.punctuation_profile = computed["punctuation_profile"]

        return cls(
            ir_id=d.get("ir_id", ""),
            original_text=d.get("original_text", ""),
            topic=d.get("topic", ""),
            engine_tag=d.get("engine_tag", ""),
            beat_sheet=[BeatEntry.from_dict(b) for b in d.get("beat_sheet", [])],
            state_graph=[EntityStateTransition.from_dict(s) for s in d.get("state_graph", [])],
            style=style,
            entities=[EntityCard.from_dict(e) for e in d.get("entities", [])],
            surface_motifs=d.get("surface_motifs", []),
            particles=[Particle.from_dict(x) for x in d.get("particles", [])],
            relations=[ParticleRelation.from_dict(x) for x in d.get("relations", [])],
        )

    @classmethod
    def from_json(cls, text: str) -> "NarrativeIR":
        return cls.from_dict(json.loads(text))

    def to_dict(self) -> dict:
        return {
            "ir_id": self.ir_id,
            "original_text": self.original_text,
            "topic": self.topic,
            "engine_tag": self.engine_tag,
            "beat_sheet": [b.to_dict() for b in self.beat_sheet],
            "state_graph": [s.to_dict() for s in self.state_graph],
            "style": self.style.to_dict(),
            "entities": [e.to_dict() for e in self.entities],
            "surface_motifs": self.surface_motifs,
            "particles": [x.to_dict() for x in self.particles],
            "relations": [x.to_dict() for x in self.relations],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

# ═══════════════════════════════════════════════════════════════════════════════
# 改编蓝图 — 阶段 B Step 2
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class AdaptedBeat:
    """源 IR 一个节拍到新题材的逐拍映射"""
    source_beat_id: str = ""
    new_surface_fact: str = ""
    new_implied_derivation: str = ""
    keep_implicit: bool = True
    feasibility_check: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "AdaptedBeat":
        return cls(
            source_beat_id=d.get("source_beat_id", ""),
            new_surface_fact=d.get("new_surface_fact", ""),
            new_implied_derivation=d.get("new_implied_derivation", ""),
            keep_implicit=d.get("keep_implicit", True),
            feasibility_check=d.get("feasibility_check", ""),
        )

    def to_dict(self) -> dict:
        return {
            "source_beat_id": self.source_beat_id,
            "new_surface_fact": self.new_surface_fact,
            "new_implied_derivation": self.new_implied_derivation,
            "keep_implicit": self.keep_implicit,
            "feasibility_check": self.feasibility_check,
        }


@dataclass
class AdaptedStateTransition:
    """源 IR 一个状态转移到新题材的实体映射"""
    new_entity: str = ""
    new_from_state: str = ""
    new_trigger_action: str = ""
    new_to_state: str = ""
    new_constraint: str = ""
    feasibility_check: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "AdaptedStateTransition":
        return cls(
            new_entity=d.get("new_entity", ""),
            new_from_state=d.get("new_from_state", ""),
            new_trigger_action=d.get("new_trigger_action", ""),
            new_to_state=d.get("new_to_state", ""),
            new_constraint=d.get("new_constraint", ""),
            feasibility_check=d.get("feasibility_check", ""),
        )

    def to_dict(self) -> dict:
        return {
            "new_entity": self.new_entity,
            "new_from_state": self.new_from_state,
            "new_trigger_action": self.new_trigger_action,
            "new_to_state": self.new_to_state,
            "new_constraint": self.new_constraint,
            "feasibility_check": self.feasibility_check,
        }


@dataclass
class MappedParticle:
    """源粒子在新题材中的编译结果：逐 ID 1:1 等价。"""
    source_id: str = ""           # 对应源 Particle.id
    new_surface_value: str = ""   # 新题材中的表层载体（人读描述）
    anchor_tokens: list[str] = field(default_factory=list)
    # ★ 落地锚点：成稿正文里必须出现的具体词/短语（1-3 个），
    # 用来确定性验证这颗粒子真的写进了正文，而不只是蓝图里声明了。
    # 例：P4 镜像前辈 → ["老周", "核心线"]
    invariant_check: str = ""     # 自证满足源粒子的 invariant_rule
    disposition: str = ""         # exact | equivalent | weaker（降级需注明原因）

    @classmethod
    def from_dict(cls, d: dict) -> "MappedParticle":
        if not d: return cls()
        return cls(source_id=d.get("source_id",""), new_surface_value=d.get("new_surface_value",""),
                   anchor_tokens=d.get("anchor_tokens", []),
                   invariant_check=d.get("invariant_check",""), disposition=d.get("disposition",""))

    def to_dict(self) -> dict:
        return {"source_id":self.source_id, "new_surface_value":self.new_surface_value,
                "anchor_tokens":self.anchor_tokens,
                "invariant_check":self.invariant_check, "disposition":self.disposition}


@dataclass
class MappedRelation:
    """源关系边在新题材中的覆盖声明。"""
    source_id: str = ""
    target_id: str = ""
    mapped: bool = True           # 是否覆盖
    downgrade: bool = False       # 是否降级

    @classmethod
    def from_dict(cls, d: dict) -> "MappedRelation":
        if not d: return cls()
        return cls(source_id=d.get("source_id",""), target_id=d.get("target_id",""),
                   mapped=d.get("mapped",True), downgrade=d.get("downgrade",False))

    def to_dict(self) -> dict:
        return {"source_id":self.source_id, "target_id":self.target_id,
                "mapped":self.mapped, "downgrade":self.downgrade}


@dataclass
class AdaptationBlueprint:
    """从源 NarrativeIR 到新题材的逻辑蓝图 — 此步严禁写正文"""
    blueprint_id: str = ""
    source_ir_id: str = ""
    new_topic: str = ""
    new_engine_tag: str = ""
    beat_mappings: list = field(default_factory=list)
    state_mappings: list = field(default_factory=list)
    style_inheritance: str = ""
    entities: list[EntityCard] = field(default_factory=list)  # ★ 新题材角色定位表
    mapped_particles: list[MappedParticle] = field(default_factory=list)
    mapped_relations: list[MappedRelation] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "AdaptationBlueprint":
        return cls(
            blueprint_id=d.get("blueprint_id", ""),
            source_ir_id=d.get("source_ir_id", ""),
            new_topic=d.get("new_topic", ""),
            new_engine_tag=d.get("new_engine_tag", ""),
            beat_mappings=[AdaptedBeat.from_dict(b) for b in d.get("beat_mappings", [])],
            state_mappings=[AdaptedStateTransition.from_dict(s) for s in d.get("state_mappings", [])],
            style_inheritance=d.get("style_inheritance", ""),
            entities=[EntityCard.from_dict(e) for e in d.get("entities", [])],
            mapped_particles=[MappedParticle.from_dict(x) for x in d.get("mapped_particles", [])],
            mapped_relations=[MappedRelation.from_dict(x) for x in d.get("mapped_relations", [])],
        )

    def to_dict(self) -> dict:
        return {
            "blueprint_id": self.blueprint_id,
            "source_ir_id": self.source_ir_id,
            "new_topic": self.new_topic,
            "new_engine_tag": self.new_engine_tag,
            "beat_mappings": [b.to_dict() for b in self.beat_mappings],
            "state_mappings": [s.to_dict() for s in self.state_mappings],
            "style_inheritance": self.style_inheritance,
            "entities": [e.to_dict() for e in self.entities],
            "mapped_particles": [x.to_dict() for x in self.mapped_particles],
            "mapped_relations": [x.to_dict() for x in self.mapped_relations],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)
