#!/usr/bin/env python3
"""
防洗稿门禁测试

正向：10 篇跨领域改编的重合率都应是个位数，全部通过
负向：换词洗稿（保留原句 + 名词替换）必须被 error 拦截

校准依据（10 篇实测）：
  Jaccard 0.6%–6.0%，最长连续相同 3–12 字
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import NarrativeIR
from post_dna.validator import IRValidator, validate_adapted_post

BASE = Path(__file__).resolve().parent / "pressure"

POSITIVE = [
    ("01", "01_layoff_docs", "01_freelancer_sourcefile"),
    ("02", "02_mechanic_upsell", "02_salary_negotiation"),
    ("03", "03_hotel_reflection", "03_partner_transfer"),
    ("04", "04_helmet_landlord", "04_flipflop_owner"),
    ("05", "05_harsh_boss", "05_dorm_warden"),
    ("06", "06_relative_borrow", "06_classmate_free"),
    ("07", "07_noise_revenge", "07_roommate_revenge"),
    ("08", "08_camera_claim", "08_training_refund"),
    ("09", "09_market_maybach", "09_hospital_director"),
    ("10", "10_blind_date_mixup", "10_wrong_group"),
]

NEGATIVE = [
    ("换词洗稿", "ir_negative_paraphrase_source.json",
     "draft_negative_paraphrase_copy.txt", "照抄"),
]

# 同义词洗场景：n-gram 抓不住（实测 3-gram 仅 7%），必须靠母题门禁
MOTIF_WASH = ("同义词洗场景", "ir_negative_paraphrase_source.json",
              "draft_negative_motif_wash.txt")


def check(text: str, original: str) -> tuple[float, int]:
    """返回 (Jaccard, 最长连续汉字数)"""
    n = 3
    A = {original[i:i+n] for i in range(len(original) - n + 1)}
    B = {text[i:i+n] for i in range(len(text) - n + 1)}
    jac = len(A & B) / max(len(A | B), 1)
    length, _, _ = IRValidator._longest_common_segment(original, text)
    return jac, length


def main():
    print("=" * 62)
    print("防洗稿门禁测试")
    print("=" * 62)
    ok_all = True

    print("\n── 正向：跨领域改编应低重合 ──")
    print(f"{'#':4s} {'Jaccard':>8s} {'最长连续':>8s} {'verdict':>10s}")
    print("-" * 34)
    for n, ir_name, draft_name in POSITIVE:
        ir = NarrativeIR.from_dict(json.loads((BASE / "ir" / f"{ir_name}.json").read_text()))
        draft = (BASE / "draft" / f"{draft_name}.txt").read_text()
        jac, lcs = check(draft, ir.original_text)
        res = validate_adapted_post(draft, ir)
        # 只关心洗稿相关的 error
        sim_errs = [e for e in res.errors if "相似度门禁" in e]
        verdict = "OK" if not sim_errs else "FAIL"
        if sim_errs:
            ok_all = False
        print(f"{n:4s} {jac:7.1%} {lcs:7d}字 {verdict:>10s}")
        for e in sim_errs[:1]:
            print(f"      ❌ {e[:70]}")
    print("  实测区间: Jaccard 0.6%–6.0%, 最长连续 3–12 字")

    print("\n── 负向：换词洗稿必须被拦截 ──")
    for desc, ir_file, draft_file, _marker in NEGATIVE:
        ir = NarrativeIR.from_dict(json.loads((BASE / ir_file).read_text()))
        draft = (BASE / draft_file).read_text()
        jac, lcs = check(draft, ir.original_text)
        res = validate_adapted_post(draft, ir)
        sim_errs = [e for e in res.errors if "相似度门禁" in e]
        caught = len(sim_errs) >= 2  # Jaccard + 连续子串 双报
        print(f"  {'✅' if caught else '❌'} {desc}: Jaccard {jac:.0%}, 最长连续 {lcs} 字 → {len(sim_errs)} 条 error")
        if not caught:
            ok_all = False
        for e in sim_errs:
            print(f"      {e[:78]}")

    # ── 同义词洗场景：母题门禁 ──
    print("\n── 母题门禁：同义词洗场景（n-gram 抓不住）──")
    desc, ir_file, draft_file = MOTIF_WASH
    ir = NarrativeIR.from_dict(json.loads((BASE / ir_file).read_text()))
    draft = (BASE / draft_file).read_text()
    jac, lcs = check(draft, ir.original_text)
    res = validate_adapted_post(draft, ir)
    motif_errs = [e for e in res.errors if "母题门禁" in e]
    caught = len(motif_errs) >= 1
    print(f"  {'✅' if caught else '❌'} {desc}: 3-gram {jac:.1%}, 最长连续 {lcs} 字")
    print(f"      → n-gram 未达 {0.25:.0%} 警戒线（这正是漏点），靠母题门禁拦截")
    if caught:
        for e in motif_errs:
            print(f"      {e[:88]}")
    else:
        ok_all = False
        print("      ❌ 未拦截")

    print("\n" + "=" * 62)
    print("✅ 全部通过" if ok_all else "❌ 存在失败项")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())