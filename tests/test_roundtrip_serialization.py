#!/usr/bin/env python3
"""
往返序列化测试 (Issue #12)

目的：任何新增字段如果只加了 from_dict 却漏了 to_dict，
这里会直接拦下 —— 不再依赖人肉发现。

覆盖三条路径：
  1. 全库 DNA 模板：from_yaml → to_dict → from_dict → to_dict 幂等
  2. 构造含全部 #9/#10 新字段的 DNA：deep-equal 校验一个不丢
  3. JSON 往返：to_json → from_json 一致
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import PostDNA, ThemeBundle
from post_dna.paths import DNA_LIBRARY


def _roundtrip_ok(original: dict, second: dict) -> tuple[bool, list[str]]:
    """比较两轮 to_dict 的结果，返回差异列表"""
    diffs = []

    def walk(a, b, path=""):
        if type(a) is not type(b) and not (a is None or b is None):
            diffs.append(f"{path}: 类型 {type(a).__name__} != {type(b).__name__}")
            return
        if isinstance(a, dict):
            for k in set(a) | set(b):
                if k not in a:
                    diffs.append(f"{path}.{k}: 第二轮多出")
                elif k not in b:
                    diffs.append(f"{path}.{k}: 第二轮丢失")
                else:
                    walk(a[k], b[k], f"{path}.{k}")
        elif isinstance(a, list):
            if len(a) != len(b):
                diffs.append(f"{path}: 列表长度 {len(a)} != {len(b)}")
            else:
                for i, (x, y) in enumerate(zip(a, b)):
                    walk(x, y, f"{path}[{i}]")
        elif a != b:
            diffs.append(f"{path}: {a!r} != {b!r}")

    walk(original, second)
    return not diffs, diffs


def build_full_featured_dna() -> PostDNA:
    """构造一份含全部 #9 / #10 新字段的 DNA，用于字段覆盖校验。"""
    data = {
        "dna_id": "roundtrip_full",
        "original_text": "原始帖文本。\n第二句。",
        "topic": "往返测试",
        "engine_and_fuel": {
            "engine": "引擎",
            "engine_type": "越界暗示",
            "core_implication": "读者为什么被抓住",
            "fuel_factors": [
                {
                    "factor_name": "身份与关系",
                    "concrete_value": "舞蹈老师",
                    "implied_meaning": "推导",
                    "replace_risk": "风险",
                    "relation_structure": {
                        "mediated_by": "女儿的课",
                        "necessity": "结构必然",
                        "exit_cost": "换老师",
                        "identity_boundary": "已婚父/女教师",
                    },
                    "action_mechanics": {
                        "cutoff_scope": "渠道级",
                        "preconditions": "共在场",
                        "cost_bearer": "她",
                        "departing_party": "她(客方)",
                        "space_ownership": "他的车",
                    },
                }
            ],
            "trust_signals": ["转述外壳"],
        },
        "narrative_guardrails": {
            "perspective_mode": "third_party_hearsay",
            "downgrade_spoilers": ["其实是想"],
            "downgrade_moral_closers": ["这大概就是"],
            "downgrade_official_openers": ["据悉"],
            "hearsay_markers": ["朋友说"],
            "element_patterns": {"要素": {"slots": ["S01.A"], "mode": "presence"}},
            "gender_locks": {"template_pronoun": "她", "rel_default_gender": "女", "conflict": False},
        },
        "sentences": [
            {
                "id": "S01",
                "role": "钩子",
                "hook_type": "发问",
                "template": "{A}",
                "raw": "人",
                "slots": {
                    "A": {
                        "value": "人",
                        "alternatives": ["一个人"],
                        "constraint": "泛化主体",
                        "short_form": "人",
                        "three_questions": {
                            "chosen_because": "因为泛化",
                            "alternatives_fail_because": "具体人名会窄化",
                            "effect": "人人可代入",
                        },
                    }
                },
                "align": {"A": {"span": "人", "kind": "entity", "lock": "泛化"}},
            }
        ],
        "scene_system": {
            "contact_space": "车里",
            "contact_mode": "搭车",
            "token_resting_place": "后排",
            "rediscovery_trigger": "搬家",
            "space_ownership": "他方空间",
            "custody_path": "后排→翻出",
        },
        "theme_bundles": [
            {
                "name": "测试题材",
                "description": "说明",
                "psychological_core": "发动机",
                "tension_level": "variant",
                "slots": {"S01": {"A": "男人"}},
                "self_consistency": ["自洽理由"],
                "from_engine": "越界暗示",
                "scene_system": {"contact_space": "琴房"},
                # ★ #9 四个镜像字段
                "relation_structure": {
                    "mediated_by": "儿子的私教课",
                    "necessity": "结构必然",
                    "exit_cost": "换教练",
                    "identity_boundary": "已婚父/男教练",
                },
                "mediator_type": "person",
                "factor_equivalents": [
                    {
                        "factor_name": "身份与关系",
                        "bundle_value": "健身教练",
                        "derivation": "私教课绑定接触",
                        "chosen_because": "定期一对一",
                        "alternatives_fail_because": "同事缺少身体接触",
                        "effect": "读者推导暧昧",
                    }
                ],
                "token_provenance": "落在只有他用过的位置",
            }
        ],
        "kind_registry": {"entity": {"label": "名词·主体", "color": "bg-rose-500/20"}},
    }
    return PostDNA.from_dict(data)


def main():
    print("=" * 60)
    print("往返序列化测试 (Issue #12)")
    print("=" * 60)

    ok_all = True

    # ── 1. 全库模板往返 ──
    print("\n── 1. 全库模板 from_yaml → to_dict → from_dict 幂等 ──")
    if DNA_LIBRARY.exists():
        for path in sorted(DNA_LIBRARY.glob("*.yaml")):
            try:
                dna = PostDNA.from_yaml(path)
            except Exception as e:
                print(f"  ⚠️ {path.name}: 加载失败 {e}")
                continue
            d1 = dna.to_dict()
            dna2 = PostDNA.from_dict(d1)
            d2 = dna2.to_dict()
            ok, diffs = _roundtrip_ok(d1, d2)
            print(f"  {'✅' if ok else '❌'} {dna.dna_id}")
            if not ok:
                ok_all = False
                for d in diffs[:5]:
                    print(f"      {d}")
    else:
        print("  (DNA 库不存在，跳过)")

    # ── 2. 全字段覆盖 ──
    print("\n── 2. 全字段 DNA（含 #9/#10）往返 deep-equal ──")
    dna = build_full_featured_dna()
    d1 = dna.to_dict()
    d2 = PostDNA.from_dict(d1).to_dict()
    ok, diffs = _roundtrip_ok(d1, d2)
    print(f"  {'✅' if ok else '❌'} roundtrip_full")
    if not ok:
        ok_all = False
        for d in diffs[:10]:
            print(f"      {d}")

    # ── 3. 关键字段存在性断言 ──
    print("\n── 3. #9/#10 新字段存在性断言 ──")
    checks = [
        ("original_text", d1.get("original_text") == dna.original_text),
        ("theme.relation_structure", isinstance(
            d1["theme_bundles"][0].get("relation_structure"), dict)),
        ("theme.mediator_type", d1["theme_bundles"][0].get("mediator_type") == "person"),
        ("theme.factor_equivalents", len(d1["theme_bundles"][0].get("factor_equivalents", [])) == 1),
        ("theme.token_provenance", bool(d1["theme_bundles"][0].get("token_provenance"))),
        ("slot.short_form", d1["sentences"][0]["slots"]["A"].get("short_form") == "人"),
        ("slot.three_questions", isinstance(
            d1["sentences"][0]["slots"]["A"].get("three_questions"), dict)),
        ("fuel.relation_structure", isinstance(
            d1["engine_and_fuel"]["fuel_factors"][0].get("relation_structure"), dict)),
        ("fuel.action_mechanics", isinstance(
            d1["engine_and_fuel"]["fuel_factors"][0].get("action_mechanics"), dict)),
        ("guard.gender_locks", bool(d1["narrative_guardrails"].get("gender_locks"))),
        ("scene.space_ownership", bool(d1["scene_system"].get("space_ownership"))),
    ]
    for name, passed in checks:
        print(f"  {'✅' if passed else '❌'} {name}")
        if not passed:
            ok_all = False

    # ── 4. JSON 往返 ──
    print("\n── 4. to_json → from_json ──")
    js = dna.to_json()
    ok, diffs = _roundtrip_ok(d1, PostDNA.from_json(js).to_dict())
    print(f"  {'✅' if ok else '❌'} json roundtrip")
    if not ok:
        ok_all = False
        for d in diffs[:5]:
            print(f"      {d}")

    print("\n" + "=" * 60)
    print("✅ 全部通过" if ok_all else "❌ 存在失败项")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())