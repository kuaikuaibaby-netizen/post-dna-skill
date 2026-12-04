#!/usr/bin/env python3
"""
体裁路由 + 多态 Schema 测试

核心命题：
  1. 不同体裁用不同核心字段，不再用一个万能 Schema 硬套
  2. 原帖确实缺失的要素可显式声明 null，不必编造（防幻觉）
  3. 每个槽位的 source_quote 必须逐字来自原文（逐字锚定）
  4. 不合任何原型的帖子标 unclassified 转人工，不硬拆
"""
import sys
import json
import copy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import NarrativeIR, load_genres
from post_dna.validator import validate_ir

BASE = Path(__file__).resolve().parent / "genre"


def load(name):
    return json.loads((BASE / f"{name}.json").read_text(encoding="utf-8"))


def check(label, cond, extra=""):
    print(f"  {'✅' if cond else '❌'} {label}" + (f"  {extra}" if extra and not cond else ""))
    return cond


def main():
    ok = True
    print("=" * 66)
    print("体裁路由 + 多态 Schema 测试")
    print("=" * 66)

    genres = load_genres()
    print(f"\n已注册体裁 {len(genres)} 种：")
    for k, v in genres.items():
        print(f"  {k:22s} {v.get('label','')}")

    # ── 1. 三种非叙事体裁全部通过 ──
    print("\n── 1. 非叙事体裁校验（无 beat_sheet / 无粒子图）──")
    for name, expect_genre in [("howto", "howto_checklist"),
                               ("opinion", "opinion_hot_take"),
                               ("deepdive", "deep_dive")]:
        data = load(name)
        res = validate_ir(NarrativeIR.from_dict(data))
        ok &= check(f"{expect_genre} 通过（errs={len(res.errors)}）", not res.errors,
                    "；".join(res.errors[:2]))

    # ── 2. null_slots 合法化：缺槽位但显式声明 → 不报错 ──
    print("\n── 2. null_slots：显式声明缺失不报错 ──")
    d = copy.deepcopy(load("howto"))
    d["genre_slots"] = [x for x in d["genre_slots"] if x["key"] != "risks"]
    d["null_slots"] = ["risks"]
    res = validate_ir(NarrativeIR.from_dict(d))
    ok &= check("声明 null 后通过", not res.errors, "；".join(res.errors[:2]))

    # ── 3. 缺槽位又没声明 null → 报错 ──
    print("\n── 3. 缺槽位且未声明 null → 报错 ──")
    d2 = copy.deepcopy(load("howto"))
    d2["genre_slots"] = [x for x in d2["genre_slots"] if x["key"] != "risks"]
    d2["null_slots"] = []
    res2 = validate_ir(NarrativeIR.from_dict(d2))
    ok &= check("拦截", any("缺少核心槽位" in e for e in res2.errors),
                str([e[:60] for e in res2.errors]))

    # ── 4. source_quote 幻觉 → 报错 ──
    print("\n── 4. source_quote 不是原文子串（幻觉）→ 报错 ──")
    d3 = copy.deepcopy(load("howto"))
    d3["genre_slots"][0]["source_quote"] = "煮豆腐一定要先焯水三分钟"  # 原文没有
    res3 = validate_ir(NarrativeIR.from_dict(d3))
    ok &= check("拦截", any("疑似幻觉" in e for e in res3.errors),
                str([e[:60] for e in res3.errors]))

    # ── 5. 缺 source_quote → 报错 ──
    print("\n── 5. 槽位缺 source_quote → 报错 ──")
    d4 = copy.deepcopy(load("howto"))
    d4["genre_slots"][0]["source_quote"] = ""
    res4 = validate_ir(NarrativeIR.from_dict(d4))
    ok &= check("拦截", any("缺少 source_quote" in e for e in res4.errors),
                str([e[:60] for e in res4.errors]))

    # ── 6. unclassified 兜底：不套模板，只 warning ──
    print("\n── 6. unclassified：转人工，不硬拆 ──")
    d5 = {
        "ir_id": "weird_post", "genre": "unclassified",
        "original_text": "今天天气不错。\n心情还行。\n就这样吧。",
        "topic": "碎片化的情绪记录",
        "style": {"perspective": "first_person", "register": "colloquial"},
        "genre_slots": [], "null_slots": [],
        "beat_sheet": [], "state_graph": [], "entities": [],
        "particles": [], "relations": [], "surface_motifs": [],
    }
    res5 = validate_ir(NarrativeIR.from_dict(d5))
    ok &= check("不报 error", not res5.errors, "；".join(res5.errors[:2]))
    ok &= check("给出转人工 warning",
                any("转人工" in w for w in res5.warnings),
                str([w[:50] for w in res5.warnings]))

    # ── 7. 未知体裁 → 报错 ──
    print("\n── 7. 未知体裁 → 报错 ──")
    d6 = copy.deepcopy(load("howto"))
    d6["genre"] = "totally_made_up"
    res6 = validate_ir(NarrativeIR.from_dict(d6))
    ok &= check("拦截", any("未知体裁" in e for e in res6.errors),
                str([e[:50] for e in res6.errors]))

    # ── 8. 未声明体裁 → warning（不阻塞旧夹具）──
    print("\n── 8. 未声明体裁 → warning 不阻塞 ──")
    d7 = copy.deepcopy(load("howto"))
    del d7["genre"]
    res7 = validate_ir(NarrativeIR.from_dict(d7))
    ok &= check("不报 genre 相关 error",
                not any("体裁" in e for e in res7.errors),
                str([e[:50] for e in res7.errors]))
    ok &= check("给出 warning", any("未声明体裁" in w for w in res7.warnings))

    print("\n" + "=" * 66)
    print("✅ 全部通过" if ok else "❌ 存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())