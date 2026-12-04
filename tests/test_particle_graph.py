#!/usr/bin/env python3
"""
原子功能粒子图编译测试

核心思想：拆解不能拆词（会导致换词洗稿），要拆「不可替代的功能」和「受力关系」。
新题材必须逐 ID 1:1 编译：缺一颗粒子、断一条边、偷渡一个原帖母题，都直接判 error。

四道硬约束：
  1. 完整性   — 每颗粒子都要映射
  2. 关系覆盖 — 每条边都要覆盖
  3. 表层销毁 — 新载体不得命中原帖 surface_motifs
  4. 降级说明 — disposition != exact 需给出原因
"""
import sys
import json
import copy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import NarrativeIR, AdaptationBlueprint
from post_dna.validator import validate_adapted_post

BASE = Path(__file__).resolve().parent / "pressure"


def load():
    ir = NarrativeIR.from_dict(json.loads((BASE / "ir_negative_paraphrase_source.json").read_text()))
    bp_raw = json.loads((BASE / "blueprint_offer_eve.json").read_text())
    draft = (BASE / "draft_offer_eve.txt").read_text()
    return ir, bp_raw, draft


def as_bp(raw):
    return AdaptationBlueprint.from_dict(raw)


def main():
    ir, bp_raw, draft = load()
    ok_all = True

    print("=" * 66)
    print("原子功能粒子图编译测试")
    print("=" * 66)
    print(f"\n源 IR 粒子图：{len(ir.particles)} 颗粒子 / {len(ir.relations)} 条边")
    for p in ir.particles:
        print(f"  {p.id:3s} {p.functional_role:12s} ← {p.surface_value[:32]}")
    print()
    for r_ in ir.relations:
        print(f"  {r_.source_id:>11s} --{r_.relation_type:18s}--> {r_.target_id}")

    # ── 1. 正向：完整映射 ──
    print("\n── 1. 正向：7 颗粒子 + 4 条边全部映射 ──")
    res = validate_adapted_post(draft, ir, as_bp(bp_raw))
    pg_errs = [e for e in res.errors if "粒子" in e]
    print(f"  {'✅' if not pg_errs else '❌'} errors={len(res.errors)} 「粒子」相关={len(pg_errs)}")
    if pg_errs:
        ok_all = False
        for e in pg_errs:
            print(f"      {e[:80]}")

    # ── 2. 负向：漏映射粒子 ──
    print("\n── 2. 负向：漏掉 P6/P7 ──")
    bad = copy.deepcopy(bp_raw)
    bad["mapped_particles"] = [x for x in bad["mapped_particles"]
                               if x["source_id"] not in ("P6", "P7")]
    res2 = validate_adapted_post(draft, ir, as_bp(bad))
    c2 = any("粒子图不完整" in e for e in res2.errors)
    print(f"  {'✅' if c2 else '❌'} 拦截")
    if c2:
        print(f"      {[e for e in res2.errors if '粒子图不完整' in e][0][:88]}")
    else:
        ok_all = False

    # ── 3. 负向：断掉关系边 ──
    print("\n── 3. 负向：断掉 P3→P4（剥夺关系）──")
    bad3 = copy.deepcopy(bp_raw)
    bad3["mapped_relations"] = [x for x in bad3["mapped_relations"]
                                if not (x["source_id"] == "P3" and x["target_id"] == "P4")]
    res3 = validate_adapted_post(draft, ir, as_bp(bad3))
    c3 = any("粒子关系不完整" in e for e in res3.errors)
    print(f"  {'✅' if c3 else '❌'} 拦截")
    if c3:
        print(f"      {[e for e in res3.errors if '粒子关系不完整' in e][0][:88]}")
    else:
        ok_all = False

    # ── 4. 负向：粒子偷渡原帖母题 ──
    print("\n── 4. 负向：P5 偷渡「厨房/围裙/汤」──")
    bad4 = copy.deepcopy(bp_raw)
    for p in bad4["mapped_particles"]:
        if p["source_id"] == "P5":
            p["new_surface_value"] = "老周系着围裙在厨房端汤出来，桌边正好坐满"
    res4 = validate_adapted_post(draft, ir, as_bp(bad4))
    c4 = any("表层洗稿" in e for e in res4.errors)
    print(f"  {'✅' if c4 else '❌'} 拦截")
    if c4:
        print(f"      {[e for e in res4.errors if '表层洗稿' in e][0][:88]}")
    else:
        ok_all = False

    # ── 5. 负向：降级但没写原因 ──
    print("\n── 5. 负向：P4 标 weaker 但没写 invariant_check ──")
    bad5 = copy.deepcopy(bp_raw)
    for p in bad5["mapped_particles"]:
        if p["source_id"] == "P4":
            p["disposition"] = "weaker"
            p["invariant_check"] = ""
    res5 = validate_adapted_post(draft, ir, as_bp(bad5))
    c5 = any("未填写 invariant_check" in w for w in res5.warnings)
    print(f"  {'✅' if c5 else '❌'} warning 触发")
    if not c5:
        ok_all = False

    # ── 6. 负向：粒子声明了但成稿没写（落地检查）──
    print("\n── 6. 负向：蓝图声明了 P2，但成稿漏写「竞品分析笔记」──")
    draft_no_p2 = draft.replace("我提前做完一份竞品分析笔记带过去，", "")
    res6 = validate_adapted_post(draft_no_p2, ir, as_bp(bp_raw))
    c6 = any("粒子未落地" in e and "P2" in e for e in res6.errors)
    print(f"  {'✅' if c6 else '❌'} 拦截")
    if c6:
        print(f"      {[e for e in res6.errors if '粒子未落地' in e][0][:88]}")
    else:
        ok_all = False

    # ── 7. 负向：粒子缺 anchor_tokens → warning ──
    print("\n── 7. 负向：P4 没给 anchor_tokens → 应报 warning ──")
    bad7 = copy.deepcopy(bp_raw)
    for p in bad7["mapped_particles"]:
        if p["source_id"] == "P4":
            p["anchor_tokens"] = []
    res7 = validate_adapted_post(draft, ir, as_bp(bad7))
    c7 = any("未提供 anchor_tokens" in w for w in res7.warnings)
    print(f"  {'✅' if c7 else '❌'} warning 触发")
    if not c7:
        ok_all = False

    # ── 8. 向后兼容：源 IR 无粒子表时不做编译检查 ──
    print("\n── 6. 向后兼容：源 IR 无 particles（旧夹具）──")
    ir_old = NarrativeIR.from_dict({
        "ir_id": "old", "original_text": "旧帖文本内容。", "topic": "t",
        "beat_sheet": [{"id": "B01", "exact_quote": "旧帖文本内容。",
                        "surface_fact": "f", "implied_derivation": "i", "info_drop": "d"}],
        "state_graph": [{"entity": "e", "from_state": "a", "trigger_action": "b",
                         "to_state": "c", "constraint": "k",
                         "evidence_quotes": ["旧帖文本内容。"]}],
        "style": {"perspective": "first_person", "register": "colloquial"},
    })
    res6 = validate_adapted_post("一段完全不相关的改编文本内容。", ir_old, as_bp(bp_raw))
    c6 = not any("粒子" in e for e in res6.errors)
    print(f"  {'✅' if c6 else '❌'} 未误报")
    if not c6:
        ok_all = False

    print("\n" + "=" * 66)
    print("✅ 全部通过" if ok_all else "❌ 存在失败项")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())