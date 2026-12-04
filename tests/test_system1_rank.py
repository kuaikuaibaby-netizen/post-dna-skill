#!/usr/bin/env python3
"""
System-1 候选排序测试

核心命题：
  1. 相对排序有效（v3 > v2 > v1，与人工仲裁一致）
  2. 离散度可检测——分不动的后端要能被识别出来，而不是给出假排序
  3. 后端不可用时优雅降级，不崩

设计边界（写进测试，防止后人误用）：
  · 只做相对排序，不做绝对 pass/fail —— 小模型 ECE 差，绝对分会误杀
  · 生成式模型不适合打分 —— 实测 Qwen2.5-7B 三版同分 8.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.system1 import System1Client, rank_drafts, score_text

BASE = Path(__file__).resolve().parent / "pressure"


def check(label, cond, extra=""):
    print(f"  {'✅' if cond else '❌'} {label}" + (f"  {extra}" if extra and not cond else ""))
    return cond


def main():
    ok = True
    print("=" * 62)
    print("System-1 候选排序测试")
    print("=" * 62)

    client = System1Client.from_config()
    print(f"\n后端: {client.backend}  {client.endpoint}")

    # ── 1. 健康检查 ──
    print("\n── 1. 后端可用性 ──")
    healthy = client.healthy()
    ok &= check("后端健康", healthy, "后端不可用，跳过后序测试")
    if not healthy:
        print("\n⚠️ 后端未启动，仅验证配置加载逻辑")
        ok &= check("配置可加载", client.endpoint.startswith("http"))
        print("\n" + "=" * 62)
        print("✅ 配置层通过（后端离线）" if ok else "❌ 失败")
        return 0 if ok else 1

    # ── 2. 人工仲裁样本上的排序正确性 ──
    print("\n── 2. 排序正确性（人工仲裁：v3 > v2 > v1）──")
    items = [
        ("v1_老陈礼盒", (BASE / "draft_offer_eve.txt").read_text()),
        ("v2_老周酒局", (BASE / "draft_offer_eve_v2.txt").read_text()),
        ("v3_纯办公室", (BASE / "draft_offer_eve_v3.txt").read_text()),
    ]
    ranked = client.rank(items)
    order = [x["name"] for x in ranked]
    expected = ["v3_纯办公室", "v2_老周酒局", "v1_老陈礼盒"]
    ok &= check(f"排序 = {order}", order == expected, f"期望 {expected}")
    ok &= check(f"离散度 {ranked[0]['spread']} > 0", ranked[0]["spread"] > 0)
    ok &= check("未被判为退化", not ranked[0]["degenerate"])

    # ── 3. 退化检测：同一段文本重复 N 次，离散度应为 0 ──
    print("\n── 3. 退化检测（同一文本 ×3，应判退化）──")
    same = [("dup_a", items[2][1]), ("dup_b", items[2][1]), ("dup_c", items[2][1])]
    ranked_dup = client.rank(same)
    ok &= check("离散度 = 0", ranked_dup[0]["spread"] == 0)
    ok &= check("被判为退化（排序不可用）", ranked_dup[0]["degenerate"])

    # ── 4. 单条打分返回结构 ──
    print("\n── 4. score() 返回结构 ──")
    r = score_text(items[2][1])
    ok &= check("含 total", isinstance(r.get("total"), float) and r["total"] > 0)
    ok &= check("含 dims", isinstance(r.get("dims"), dict) and len(r["dims"]) > 0)
    ok &= check("无 error", not r.get("error"))

    # ── 5. 后端不可用时优雅降级 ──
    print("\n── 5. 错误端点优雅降级（不抛异常）──")
    bad = System1Client(backend="laya", endpoint="http://127.0.0.1:1/nope", timeout=2)
    r_bad = bad.score("测试")
    ok &= check("返回 error 而不抛异常", "error" in r_bad)
    ok &= check("total 归零", r_bad.get("total") == 0.0)
    ok &= check("healthy() 为 False", not bad.healthy())

    print("\n" + "=" * 62)
    print("✅ 全部通过" if ok else "❌ 存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())