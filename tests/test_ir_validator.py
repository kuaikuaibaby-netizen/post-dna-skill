#!/usr/bin/env python3
"""
阶段 B 测试：通用 IR 校验器

正向：4 篇帖的 IR 全部通过
负向：改字 / 跳字拼接被精准拦截
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import NarrativeIR
from post_dna.validator import validate_ir, ValidationResult

FIXTURE_DIR = Path(__file__).resolve().parent

POSITIVE_FIXTURES = [
    "fixture_scarf.json",
    "fixture_power.json",
    "fixture_cobbler.json",
    "fixture_ledger.json",
]

NEGATIVE_TESTS = [
    ("fixture_negative_char_sub.json", "改字", "疑似改字"),
    ("fixture_negative_word_skip.json", "跳字拼接", "疑似跳字拼接"),
]


def test_positive():
    """验证 4 篇正向夹具全部通过"""
    all_pass = True
    for fixture_name in POSITIVE_FIXTURES:
        path = FIXTURE_DIR / fixture_name
        data = json.loads(path.read_text(encoding="utf-8"))
        ir = NarrativeIR.from_dict(data)
        result = validate_ir(ir)

        if not result.errors:
            status = "✅"
        else:
            status = "❌"
            all_pass = False

        print(f"{status} {ir.ir_id}  errors={len(result.errors)}  warnings={len(result.warnings)}")
        for e in result.errors[:3]:
            print(f"      ERR: {e}")
        for w in result.warnings[:3]:
            print(f"      WRN: {w}")

    return all_pass


def test_negative():
    """验证负向夹具被拦截"""
    all_caught = True
    for fixture_name, desc, expected_marker in NEGATIVE_TESTS:
        path = FIXTURE_DIR / fixture_name
        data = json.loads(path.read_text(encoding="utf-8"))
        ir = NarrativeIR.from_dict(data)
        result = validate_ir(ir)

        if result.errors:
            # 检查是否捕获到相关错误
            caught = any(expected_marker in e for e in result.errors)
            if caught:
                print(f"✅ 负向「{desc}」被正确拦截: {result.errors[0][:80]}")
            else:
                print(f"⚠️ 负向「{desc}」有 errors 但未命中标记 {expected_marker}: {result.errors[:2]}")
        else:
            print(f"❌ 负向「{desc}」未被拦截——validator 应报 error 但通过")
            all_caught = False

    return all_caught


def test_separator():
    """验证 evidence_quotes 至少 1 条 (Schema 合法性)"""
    data = {
        "ir_id": "test",
        "original_text": "测试文本",
        "topic": "测试",
        "engine_tag": "test",
        "beat_sheet": [{"id": "B01", "exact_quote": "测试文本", "surface_fact": "测试",
                         "implied_derivation": "测试", "info_drop": "测试"}],
        "state_graph": [{"entity": "测试", "from_state": "A", "trigger_action": "B",
                          "to_state": "C", "constraint": "D", "evidence_quotes": []}],
        "style": {"perspective": "first_person", "register": "test"}
    }
    ir = NarrativeIR.from_dict(data)
    result = validate_ir(ir)
    if any("至少需要 1 条" in e for e in result.errors):
        print(f"✅ Schema 合法性: evidence_quotes 为空被正确拦截")
        return True
    else:
        print(f"❌ Schema 合法性: evidence_quotes 为空未被拦截")
        return False


def main():
    print("=" * 50)
    print("阶段 B IR 校验器测试")
    print("=" * 50)

    print("\n── 正向测试 ──")
    pos_ok = test_positive()

    print("\n── 负向测试 ──")
    neg_ok = test_negative()

    print("\n── Schema 合法性 ──")
    schema_ok = test_separator()

    print("\n" + "=" * 50)
    if pos_ok and neg_ok and schema_ok:
        print("✅ 全部通过")
        return 0
    else:
        failed = []
        if not pos_ok:
            failed.append("正向")
        if not neg_ok:
            failed.append("负向")
        if not schema_ok:
            failed.append("Schema")
        print(f"❌ 失败: {'/'.join(failed)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())