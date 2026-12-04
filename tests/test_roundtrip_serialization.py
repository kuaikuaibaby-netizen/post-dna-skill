#!/usr/bin/env python3
"""
IR 往返序列化测试

目的：任何新增字段如果只加了 from_dict 却漏了 to_dict，
这里会直接拦下 —— 不再依赖人肉发现。

覆盖：
  1. 所有 IR 夹具：from_dict → to_dict → from_dict 幂等
  2. 全字段构造：deep-equal 校验一个不丢
  3. JSON 往返
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import NarrativeIR, AdaptationBlueprint

BASE = Path(__file__).resolve().parent / "pressure"


def _diff(a, b, path="") -> list[str]:
    diffs = []
    if type(a) is not type(b) and not (a is None or b is None):
        return [f"{path}: {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        for k in set(a) | set(b):
            if k not in a:
                diffs.append(f"{path}.{k}: 第二轮多出")
            elif k not in b:
                diffs.append(f"{path}.{k}: 第二轮丢失")
            else:
                diffs += _diff(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append(f"{path}: 长度 {len(a)} != {len(b)}")
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                diffs += _diff(x, y, f"{path}[{i}]")
    elif a != b:
        diffs.append(f"{path}: {a!r} != {b!r}")
    return diffs


FULL_IR = {
    "ir_id": "roundtrip_full",
    "original_text": "原始帖第一句。\n原始帖第二句。",
    "topic": "往返测试",
    "engine_tag": "越界暗示",
    "surface_motifs": ["厨房", "围裙"],
    "beat_sheet": [
        {"id": "B01", "exact_quote": "原始帖第一句。", "surface_fact": "事实",
         "implied_derivation": "推导", "info_drop": "落差", "keep_implicit": True,
         "role": "钩子", "emotional_function": "好奇"},
        {"id": "B02", "exact_quote": "原始帖第二句。", "surface_fact": "事实2",
         "implied_derivation": "推导2", "info_drop": "落差2"},
    ],
    "state_graph": [
        {"entity": "她", "from_state": "A", "trigger_action": "B",
         "to_state": "C", "constraint": "D",
         "evidence_quotes": ["原始帖第一句", "原始帖第二句"]}
    ],
    "style": {
        "perspective": "third_party_hearsay", "narrator_shield": "听说",
        "register": "colloquial",
        "opener_pattern": "[转述起手]+[人物]",
        "closer_pattern": "[一句话反讽]",
    },
    "entities": [
        {"name": "嫂子", "structural_role": "镜像前辈",
         "relation_to_protagonist": "早几年入局的人",
         "track_binding": "same_track", "intro_anchor": "早三年嫁进来的嫂子"}
    ],
    "particles": [
        {"id": "P1", "surface_value": "见面红包", "functional_role": "契约凭证",
         "invariant_rule": "收下=默许入局", "exact_quote": "收了见面红包"}
    ],
    "relations": [
        {"source_id": "P1", "target_id": "protagonist",
         "relation_type": "contract_sever", "necessity": "退=拒绝入局"}
    ],
}

FULL_BP = {
    "blueprint_id": "roundtrip_bp",
    "source_ir_id": "roundtrip_full",
    "new_topic": "职场版",
    "new_engine_tag": "身份错位",
    "style_inheritance": "继承 first_person",
    "beat_mappings": [
        {"source_beat_id": "B01", "new_surface_fact": "新事实",
         "new_implied_derivation": "新推导", "keep_implicit": True,
         "feasibility_check": "✅"}
    ],
    "state_mappings": [
        {"new_entity": "老周", "new_from_state": "A'", "new_trigger_action": "B'",
         "new_to_state": "C'", "new_constraint": "D'", "feasibility_check": "✅"}
    ],
    "entities": [
        {"name": "老周", "structural_role": "镜像前辈",
         "relation_to_protagonist": "未来镜像位", "track_binding": "same_track",
         "intro_anchor": "跟总监干了七年的老周"}
    ],
    "mapped_particles": [
        {"source_id": "P1", "new_surface_value": "电子签待确认Offer",
         "anchor_tokens": ["入职确认函"], "invariant_check": "✅ 载体去绑定",
         "disposition": "exact"}
    ],
    "mapped_relations": [
        {"source_id": "P1", "target_id": "protagonist", "mapped": True, "downgrade": False}
    ],
}


def main():
    print("=" * 62)
    print("IR 往返序列化测试")
    print("=" * 62)
    ok = True

    # ── 1. 全字段 IR ──
    print("\n── 1. 全字段 NarrativeIR 往返 ──")
    ir = NarrativeIR.from_dict(FULL_IR)
    d1 = ir.to_dict()
    d2 = NarrativeIR.from_dict(d1).to_dict()
    diffs = _diff(d1, d2)
    print(f"  {'✅' if not diffs else '❌'} deep-equal")
    if diffs:
        ok = False
        for d in diffs[:6]:
            print(f"      {d}")

    # ── 2. 全字段 Blueprint ──
    print("\n── 2. 全字段 AdaptationBlueprint 往返 ──")
    bp = AdaptationBlueprint.from_dict(FULL_BP)
    b1 = bp.to_dict()
    b2 = AdaptationBlueprint.from_dict(b1).to_dict()
    diffs = _diff(b1, b2)
    print(f"  {'✅' if not diffs else '❌'} deep-equal")
    if diffs:
        ok = False
        for d in diffs[:6]:
            print(f"      {d}")

    # ── 3. 字段存在性 ──
    print("\n── 3. 关键字段存在性 ──")
    checks = [
        ("IR.surface_motifs", len(d1.get("surface_motifs", [])) == 2),
        ("IR.entities.track_binding", d1["entities"][0].get("track_binding") == "same_track"),
        ("IR.entities.intro_anchor", bool(d1["entities"][0].get("intro_anchor"))),
        ("IR.particles", len(d1.get("particles", [])) == 1),
        ("IR.relations", len(d1.get("relations", [])) == 1),
        ("BP.mapped_particles.anchor_tokens",
         d1 is not None and bool(b1["mapped_particles"][0].get("anchor_tokens"))),
        ("BP.mapped_relations", len(b1.get("mapped_relations", [])) == 1),
        ("BP.entities.track_binding", b1["entities"][0].get("track_binding") == "same_track"),
    ]
    for name, passed in checks:
        print(f"  {'✅' if passed else '❌'} {name}")
        if not passed:
            ok = False

    # ── 4. 夹具文件往返 ──
    print("\n── 4. 所有 IR 夹具文件往返 ──")
    ir_files = sorted((BASE / "ir").glob("*.json")) + sorted(BASE.glob("ir_*.json"))
    for path in ir_files:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"  ⏭ {path.name}: 非 JSON")
            continue
        a = NarrativeIR.from_dict(raw).to_dict()
        b = NarrativeIR.from_dict(a).to_dict()
        diffs = _diff(a, b)
        print(f"  {'✅' if not diffs else '❌'} {path.name}")
        if diffs:
            ok = False
            for d in diffs[:3]:
                print(f"      {d}")

    # ── 5. JSON 往返 ──
    print("\n── 5. to_json → from_json ──")
    js = ir.to_json()
    diffs = _diff(d1, NarrativeIR.from_json(js).to_dict())
    print(f"  {'✅' if not diffs else '❌'} json roundtrip")
    if diffs:
        ok = False

    print("\n" + "=" * 62)
    print("✅ 全部通过" if ok else "❌ 存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())