#!/usr/bin/env python3
"""
验收测试 A：拆解→还原（round-trip）
对每个模板的原版题材包 generate，断言输出与原帖逐字一致。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import PostDNA
from post_dna.paths import DNA_LIBRARY
from post_dna.generator import Generator


def test_round_trip(dna: PostDNA) -> tuple[bool | None, str]:
    """用 tension_level=original 的 bundle 生成，断言与原帖一致。
    返回 (ok, msg)。ok=None 表示跳过（无 original 题材包，不算失败）。"""
    original = dna.render().strip()
    orig_bundles = [b for b in dna.theme_bundles if b.tension_level == "original"]
    if not orig_bundles:
        return None, "无 tension_level=original 的题材包，跳过"

    gen = Generator(dna, random_seed=1)
    result = gen.generate_with_bundle(bundle=orig_bundles[0])
    generated = result.text.strip()

    if generated == original:
        return True, "✅ 还原一致"
    # Find first diff
    for i, (a, b) in enumerate(zip(original, generated)):
        if a != b:
            ctx = max(0, i - 10)
            return False, (
                f"❌ 不一致 @ 位置 {i}:\n"
                f"  原帖: ...{original[ctx:i+20]}...\n"
                f"  生成: ...{generated[ctx:i+20]}..."
            )
    return False, f"❌ 长度不同: 原帖 {len(original)} vs 生成 {len(generated)}"


def main():
    if not DNA_LIBRARY.exists():
        print("DNA 库不存在")
        return 1

    passed = 0
    failed = 0
    skipped = 0
    for path in sorted(DNA_LIBRARY.glob("*.yaml")):
        dna = PostDNA.from_yaml(path)
        ok, msg = test_round_trip(dna)
        if ok is None:
            status = "⏭"
            skipped += 1
        elif ok:
            status = "✅"
            passed += 1
        else:
            status = "❌"
            failed += 1
        print(f"{status} {dna.dna_id} ({path.name})")
        print(f"   {msg}")

    print(f"\n{'='*50}")
    print(f"结果: {passed} 通过, {failed} 失败, {skipped} 跳过")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())