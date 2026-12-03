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

@dataclass
class SlotValue:
    """槽位值：名称 + 备选池 + 约束说明"""
    slot_code: str             # e.g. "SUBJ_01", "PROP_01"
    value: str                 # 当前填充值
    alternatives: list[str] = field(default_factory=list)   # 可替换的备选值
    constraint: str = ""       # 语义约束说明（人读，校验器用）

    @classmethod
    def from_dict(cls, code: str, d: dict | str) -> "SlotValue":
        if isinstance(d, str):
            return cls(slot_code=code, value=d)
        return cls(
            slot_code=code,
            value=d.get("value", d) if isinstance(d, dict) else str(d),
            alternatives=d.get("alternatives", []) if isinstance(d, dict) else [],
            constraint=d.get("constraint", "") if isinstance(d, dict) else "",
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
                        "relation_structure": {
                            "mediated_by": f.relation_structure.mediated_by,
                            "necessity": f.relation_structure.necessity,
                            "exit_cost": f.relation_structure.exit_cost,
                            "identity_boundary": f.relation_structure.identity_boundary,
                        } if f.relation_structure else None,
                        "action_mechanics": {
                            "cutoff_scope": f.action_mechanics.cutoff_scope,
                            "preconditions": f.action_mechanics.preconditions,
                            "cost_bearer": f.action_mechanics.cost_bearer,
                            "departing_party": f.action_mechanics.departing_party,
                            "space_ownership": f.action_mechanics.space_ownership,
                        } if f.action_mechanics else None,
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