#!/usr/bin/env python3
"""
角色身份锚定测试（EntityCard）

问题：高语境称谓（男友/嫂子）自带关系坐标，换成低语境昵称（王哥/琳姐）
后关系信息归零，读者不知道这人是谁、凭什么介入。

规则：
  1. intro_anchor 非空 → 必须逐字出现在正文（error）
  2. intro_anchor 为空但称谓不透明（X哥/X姐/老X/小X）→ warning
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import NarrativeIR, AdaptationBlueprint, EntityCard
from post_dna.validator import validate_adapted_post

BASE = Path(__file__).resolve().parent / "pressure"


def load():
    ir = NarrativeIR.from_dict(json.loads((BASE / "ir_negative_paraphrase_source.json").read_text()))
    bp = AdaptationBlueprint.from_dict(
        json.loads((BASE / "blueprint_negative_paraphrase_target.json").read_text()))
    good = (BASE / "draft_onboarding_mirror.txt").read_text()
    return ir, bp, good


def main():
    print("=" * 62)
    print("角色身份锚定测试")
    print("=" * 62)
    ok_all = True

    ir, bp, good = load()

    # ── 1. 正向：所有锚点都落地 ──
    print("\n── 1. 正向：锚点全部落地 → 应通过 ──")
    res = validate_adapted_post(good, ir, bp)
    entity_errs = [e for e in res.errors if "角色悬空" in e]
    passed = not entity_errs
    print(f"  {'✅' if passed else '❌'} errors={len(res.errors)} 角色相关={len(entity_errs)}")
    if not passed:
        ok_all = False
        for e in entity_errs:
            print(f"      {e[:80]}")

    # ── 2. 负向：锚点缺失 → 应报 error ──
    print("\n── 2. 负向：删掉「内推进来的师兄」→ 应报 error ──")
    broken = good.replace("内推进来的师兄", "师兄")
    res2 = validate_adapted_post(broken, ir, bp)
    caught = any("角色悬空" in e and "师兄" in e for e in res2.errors)
    print(f"  {'✅' if caught else '❌'} 拦截结果")
    if not caught:
        ok_all = False
    for e in res2.errors:
        if "角色悬空" in e:
            print(f"      {e[:80]}")

    # ── 3. 负向：裸用不透明昵称且无锚点 → 应报 warning ──
    print("\n── 3. 负向：琳姐裸用无锚点 → 应报 warning ──")
    ir3 = NarrativeIR.from_dict({
        "ir_id": "x", "original_text": "测试文本内容在这里。", "topic": "t",
        "beat_sheet": [{"id": "B01", "exact_quote": "测试文本内容在这里。",
                        "surface_fact": "f", "implied_derivation": "i", "info_drop": "d"}],
        "state_graph": [{"entity": "e", "from_state": "a", "trigger_action": "b",
                         "to_state": "c", "constraint": "k", "evidence_quotes": ["测试文本内容在这里。"]}],
        "style": {"perspective": "first_person", "register": "colloquial"},
    })
    bp3 = AdaptationBlueprint(blueprint_id="b", entities=[
        EntityCard(name="琳姐", structural_role="镜像前辈",
                   relation_to_protagonist="老员工", intro_anchor="")])
    res3 = validate_adapted_post("今天琳姐叫我过去帮忙。", ir3, bp3)
    caught3 = any("角色称谓不透明" in w and "琳姐" in w for w in res3.warnings)
    print(f"  {'✅' if caught3 else '❌'} warning 触发")
    if not caught3:
        ok_all = False
        for w in res3.warnings:
            print(f"      {w[:80]}")

    # ── 4. 自解释称谓留空 anchor 不应报错 ──
    print("\n── 4. 「嫂子」留空 anchor（自解释）→ 不应报 warning ──")
    bp4 = AdaptationBlueprint(blueprint_id="b", entities=[
        EntityCard(name="嫂子", structural_role="镜像前辈",
                   relation_to_protagonist="早几年入局", intro_anchor="")])
    res4 = validate_adapted_post("今天嫂子叫我过去帮忙。", ir3, bp4)
    caught4 = any("角色称谓不透明" in w for w in res4.warnings)
    print(f"  {'✅' if not caught4 else '❌'} 未误报")
    if caught4:
        ok_all = False

    # ── 5. track_binding 未声明 → warning ──
    print("\n── 5. 角色未声明 track_binding → 应报 warning ──")
    bp5 = AdaptationBlueprint(blueprint_id="b", entities=[
        EntityCard(name="老陈", structural_role="镜像前辈",
                   relation_to_protagonist="未来镜像位", intro_anchor="")])
    res5 = validate_adapted_post("老陈今天又被叫回来加班。", ir3, bp5)
    caught5 = any("轨道绑定未声明" in w for w in res5.warnings)
    print(f"  {'✅' if caught5 else '❌'} warning 触发")
    if not caught5:
        ok_all = False
        for w in res5.warnings:
            print(f"      {w[:80]}")

    # ── 6. track_binding 非法取值 → warning ──
    print("\n── 6. track_binding 取值非法 → 应报 warning ──")
    bp6 = AdaptationBlueprint(blueprint_id="b", entities=[
        EntityCard(name="老陈", structural_role="镜像前辈",
                   relation_to_protagonist="未来镜像位", track_binding="随便写的",
                   intro_anchor="")])
    res6 = validate_adapted_post("老陈今天又被叫回来加班。", ir3, bp6)
    caught6 = any("轨道绑定取值非法" in w for w in res6.warnings)
    print(f"  {'✅' if caught6 else '❌'} warning 触发")
    if not caught6:
        ok_all = False

    # ── 7. 入职前夕镜像预警（重做版）→ 应 0 error ──
    print("\n── 7. 入职前夕镜像预警（重做版）→ 应通过 ──")
    bp7 = AdaptationBlueprint.from_dict(json.loads(
        (BASE / "blueprint_offer_eve.json").read_text()))
    good7 = (BASE / "draft_offer_eve.txt").read_text()
    res7 = validate_adapted_post(good7, ir, bp7)
    print(f"  {'✅' if not res7.errors else '❌'} errors={len(res7.errors)} warnings={len(res7.warnings)}")
    if res7.errors:
        ok_all = False
        for e in res7.errors[:3]:
            print(f"      {e[:80]}")

    # ── 8. 向后兼容：不传 blueprint 不报错 ──
    print("\n── 5. 不传 blueprint（旧调用方式）→ 兼容 ──")
    res5 = validate_adapted_post(good, ir)
    entity_errs5 = [e for e in res5.errors if "角色悬空" in e]
    print(f"  {'✅' if not entity_errs5 else '❌'} 向后兼容")
    if entity_errs5:
        ok_all = False

    print("\n" + "=" * 62)
    print("✅ 全部通过" if ok_all else "❌ 存在失败项")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())