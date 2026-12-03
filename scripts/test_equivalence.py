#!/usr/bin/env python3
"""
验收测试 B：题材包等价对照表
对每个 bundle 生成结构字段对照表——每个字段在新题材中的状态：
齐 / 等价 / 缺失
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import PostDNA
from post_dna.paths import DNA_LIBRARY


STRUCT_FIELDS = [
    # (类别, 字段名, 来源)
    ("关系结构", "mediated_by", lambda d: d.engine_and_fuel.fuel_factors[0].relation_structure.mediated_by if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[0].relation_structure else ""),
    ("关系结构", "necessity", lambda d: d.engine_and_fuel.fuel_factors[0].relation_structure.necessity if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[0].relation_structure else ""),
    ("关系结构", "exit_cost", lambda d: d.engine_and_fuel.fuel_factors[0].relation_structure.exit_cost if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[0].relation_structure else ""),
    ("关系结构", "identity_boundary", lambda d: d.engine_and_fuel.fuel_factors[0].relation_structure.identity_boundary if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[0].relation_structure else ""),
    ("动作力学", "cutoff_scope", lambda d: d.engine_and_fuel.fuel_factors[-1].action_mechanics.cutoff_scope if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[-1].action_mechanics else ""),
    ("动作力学", "preconditions", lambda d: d.engine_and_fuel.fuel_factors[-1].action_mechanics.preconditions if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[-1].action_mechanics else ""),
    ("动作力学", "departing_party", lambda d: d.engine_and_fuel.fuel_factors[-1].action_mechanics.departing_party if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[-1].action_mechanics else ""),
    ("动作力学", "space_ownership", lambda d: d.engine_and_fuel.fuel_factors[-1].action_mechanics.space_ownership if d.engine_and_fuel.fuel_factors and d.engine_and_fuel.fuel_factors[-1].action_mechanics else ""),
    ("场景系统", "contact_space", lambda d: d.scene_system.contact_space),
    ("场景系统", "contact_mode", lambda d: d.scene_system.contact_mode),
    ("场景系统", "token_resting_place", lambda d: d.scene_system.token_resting_place),
    ("场景系统", "rediscovery_trigger", lambda d: d.scene_system.rediscovery_trigger),
    ("场景系统", "space_ownership", lambda d: d.scene_system.space_ownership),
    ("场景系统", "custody_path", lambda d: d.scene_system.custody_path),
    ("性别", "gender_locks", lambda d: str(d.narrative_guardrails.gender_locks) if d.narrative_guardrails.gender_locks else "无"),
    ("发动机", "engine_type", lambda d: d.engine_and_fuel.engine_type),
]


def check_bundle(dna: PostDNA, bundle) -> dict:
    """对单个 bundle 生成字段状态"""
    sc_text = " ".join(bundle.self_consistency).lower()
    fields_status = {}
    for category, field, getter in STRUCT_FIELDS:
        orig_val = getter(dna)
        if not orig_val:
            fields_status[f"{category}.{field}"] = ("—", "原帖无此字段")
            continue
        # Check if self_consistency mentions related concepts
        if field in sc_text or field.replace("_", " ") in sc_text:
            fields_status[f"{category}.{field}"] = ("等价", f"self_consistency 已覆盖")
        elif any(kw in sc_text for kw in orig_val[:20].split(" ") if len(kw) >= 2):
            fields_status[f"{category}.{field}"] = ("等价", f"关键词部分匹配")
        else:
            fields_status[f"{category}.{field}"] = ("⚠ 缺失", f"self_consistency 未覆盖")
    return fields_status


def main():
    if not DNA_LIBRARY.exists():
        print("DNA 库不存在")
        return 1

    for path in sorted(DNA_LIBRARY.glob("*.yaml")):
        dna = PostDNA.from_yaml(path)
        print(f"\n{'='*60}")
        print(f"DNA: {dna.dna_id} ({dna.engine_and_fuel.engine_type})")
        print(f"{'='*60}")

        for bundle in dna.theme_bundles:
            print(f"\n  📦 {bundle.name} [{bundle.tension_level}]")
            status = check_bundle(dna, bundle)
            missing = 0
            for field, (state, note) in status.items():
                icon = "✅" if state == "等价" else "⚠️" if "缺失" in state else "—"
                if "缺失" in state:
                    missing += 1
                print(f"    {icon} {field:<35s} {state:<6s} {note}")
            if missing:
                print(f"    ⚠ {missing} 个字段未覆盖")

    return 0


if __name__ == "__main__":
    sys.exit(main())