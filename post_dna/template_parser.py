"""
template_parser.py — $变量 绑定语法解析器

借鉴 RiScript / Tracery 的核心理念：
  定义: {$name=值}     — 首次出现时定义变量并赋值
  引用: {$name}         — 后续出现时复用同一变量，自动短称派生

与现有 {SLOT_CODE} 语法完全兼容，可混用。

核心能力：
  1. 解析模板中的 {$name} 和 {$name=value}
  2. 自动发现跨句共指（同名变量 = 共指边）
  3. 定义句用全称，引用句自动派生短称
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# {$name} 或 {$name=value}
_VAR_PATTERN = re.compile(r'\{\$(\w+)(?:=([^}]+))?\}')


@dataclass
class ParsedVar:
    """解析出的一个变量"""
    name: str                  # 变量名（纯字母数字下划线，如 prop, zone, role）
    value: str | None = None   # 定义值（=号后面部分），None 表示这是引用而非定义
    is_definition: bool = False
    span_start: int = 0
    span_end: int = 0

    @property
    def is_reference(self) -> bool:
        return not self.is_definition


@dataclass
class ParsedTemplate:
    """一句模板的解析结果"""
    raw_template: str
    variables: list[ParsedVar] = field(default_factory=list)
    # 展开为 {SLOT_CODE} 兼容格式的模板文本（用于现有渲染管线）
    expanded_template: str = ""

    @property
    def definitions(self) -> list[ParsedVar]:
        return [v for v in self.variables if v.is_definition]

    @property
    def references(self) -> list[ParsedVar]:
        return [v for v in self.variables if v.is_reference]


def parse_template(template: str) -> ParsedTemplate:
    """
    解析一句模板，提取所有 {$name} / {$name=value}。

    示例：
      "有次她把{$prop=米白色围巾}落在{$zone}"
      → definitions: [prop=米白色围巾]
      → references: [zone]  (zone 是引用，在别的句子定义)
      → expanded_template: "有次她把{PROP_01}落在{ZONE_01}"
    """
    variables: list[ParsedVar] = []
    expanded = template

    for m in _VAR_PATTERN.finditer(template):
        name = m.group(1)
        value = m.group(2)
        is_def = value is not None
        pv = ParsedVar(
            name=name,
            value=value,
            is_definition=is_def,
            span_start=m.start(),
            span_end=m.end(),
        )
        variables.append(pv)

        # 生成兼容的 {SLOT_CODE} 占位符
        # 使用 name.upper() + 序号确保唯一性
        slot_code = name.upper()
        if not is_def:
            # 引用变量不加后缀，与定义共享同一 slot_code
            pass
        expanded = expanded.replace(m.group(0), f"{{{slot_code}}}", 1)

    return ParsedTemplate(
        raw_template=template,
        variables=variables,
        expanded_template=expanded,
    )


@dataclass
class CrossSentenceBinding:
    """跨句共指绑定：从模板中自动发现的同名变量关系"""
    var_name: str                      # 变量名（$prop → prop）
    definition_sentence: str           # 定义所在的句子 ID（如 S03）
    definition_slot_code: str          # 定义句中的 slot_code（如 PROP）
    reference_sentences: list[str] = field(default_factory=list)  # 引用该变量的句子 ID 列表
    reference_slot_codes: list[str] = field(default_factory=list)
    initial_value: str = ""            # 定义值
    short_form: str = ""               # 自动提取的短称


def discover_bindings(
    sentences: dict[str, ParsedTemplate],
    value_map: dict[str, str] | None = None,
) -> list[CrossSentenceBinding]:
    """
    从多句解析结果中自动发现跨句共指绑定。

    规则：
      - 同一 $name 在多句中出现
      - 有且仅有一个句子是定义（含 =value）
      - 其他句子是引用
      - 定义句的值作为全称，引用句自动派生短称
    """
    # 收集所有变量：name → [{sentence_id, is_def, value}]
    var_occurrences: dict[str, list[dict]] = {}
    for sid, pt in sentences.items():
        for pv in pt.variables:
            var_occurrences.setdefault(pv.name, []).append({
                "sentence_id": sid,
                "is_definition": pv.is_definition,
                "value": pv.value,
                "slot_code": pv.name.upper(),
            })

    bindings: list[CrossSentenceBinding] = []
    for name, occs in var_occurrences.items():
        # 只处理跨句共指：同名变量至少在 2 句中出现
        if len(occs) < 2:
            continue

        defs = [o for o in occs if o["is_definition"]]
        refs = [o for o in occs if not o["is_definition"]]

        if not defs:
            # 全是引用，无定义 → 跳过
            continue

        definition = defs[0]  # 取第一个定义
        initial_value = definition["value"] or ""
        short = _derive_short_form(initial_value)

        binding = CrossSentenceBinding(
            var_name=name,
            definition_sentence=definition["sentence_id"],
            definition_slot_code=definition["slot_code"],
            reference_sentences=[r["sentence_id"] for r in refs],
            reference_slot_codes=[r["slot_code"] for r in refs],
            initial_value=initial_value,
            short_form=short,
        )
        bindings.append(binding)

    return bindings


def _derive_short_form(full_value: str) -> str:
    """从全称提取短称。策略从 gate_rules.yaml 读取。"""
    import yaml
    try:
        from post_dna.paths import CONFIG_DIR
        rules = yaml.safe_load((CONFIG_DIR / "gate_rules.yaml").read_text(encoding="utf-8"))
        sf = rules.get("short_form", {})
        strategy = sf.get("strategy", "last_n_chinese_chars")
        n = sf.get("n_chars", 2)
    except Exception:
        strategy = "last_n_chinese_chars"
        n = 2

    if strategy in ("none", "full_value"):
        return full_value

    chars = re.findall(r"[\u4e00-\u9fff]", full_value)
    if len(chars) >= n:
        return "".join(chars[-n:])
    stripped = full_value.strip()
    return stripped[-n:] if len(stripped) >= n else stripped


def apply_bindings_to_dna(
    dna,
    sentences_data: dict[str, ParsedTemplate],
) -> None:
    """
    将自动发现的共指绑定写回 PostDNA 对象：
      - 填充 coref_edges
      - 更新 SentenceSlot 的 slots（用定义值填充）
      - 更新 align（如果有的话）
    """
    from post_dna.models import CorefEdge

    bindings = discover_bindings(sentences_data)

    for b in bindings:
        # 更新定义句的 slot value
        def_sent = dna.get_sentence(b.definition_sentence)
        if def_sent and b.definition_slot_code in def_sent.slots:
            def_sent.slots[b.definition_slot_code].value = b.initial_value

        # 更新引用句的 slot value 为短称（优先显式 short_form）
        for i, ref_sid in enumerate(b.reference_sentences):
            ref_sent = dna.get_sentence(ref_sid)
            if ref_sent and i < len(b.reference_slot_codes):
                code = b.reference_slot_codes[i]
                if code in ref_sent.slots:
                    sv = ref_sent.slots[code]
                    # 优先级: 显式 short_form > 机械派生短称
                    ref_sent.slots[code].value = sv.short_form or b.short_form

        # 添加 coref edge
        all_paths = [f"{b.definition_sentence}.{b.definition_slot_code}"]
        for i, ref_sid in enumerate(b.reference_sentences):
            if i < len(b.reference_slot_codes):
                all_paths.append(f"{ref_sid}.{b.reference_slot_codes[i]}")

        if len(all_paths) >= 2:
            edge = CorefEdge(
                entity_name=f"共指-{b.var_name}",
                slot_paths=all_paths,
                shorten_from=all_paths[0],
            )
            # 避免重复
            existing = {e.entity_name for e in dna.relation_graph.coref_edges}
            if edge.entity_name not in existing:
                dna.relation_graph.coref_edges.append(edge)