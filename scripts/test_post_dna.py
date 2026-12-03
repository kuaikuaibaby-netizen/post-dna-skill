#!/usr/bin/env python3
"""
post_dna 端到端验证脚本

读取围巾故事 DNA → 批量生成 10 条变体 → 逐条硬校验 → 输出报告
"""

import sys
from pathlib import Path

# 确保可以从仓库根目录运行
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from post_dna.paths import DNA_LIBRARY
from post_dna.models import PostDNA
from post_dna.generator import generate_variants
from post_dna.validator import validate_dna


def main():
    # 1. 加载 DNA
    dna_path = DNA_LIBRARY / "scarf_regret_v1.yaml"
    print(f"[1] 加载 DNA: {dna_path}")
    dna = PostDNA.from_yaml(dna_path)
    print(f"    帖子主题: {dna.topic}")
    print(f"    发动机: {dna.engine_and_fuel.engine}")
    print(f"    句子数: {len(dna.sentences)}")
    print(f"    共指边: {len(dna.relation_graph.coref_edges)}")
    print(f"    递进边: {len(dna.relation_graph.progression_edges)}")
    print(f"    呼应边: {len(dna.relation_graph.echo_edges)}")

    # 2. 验证 DNA 结构完整性
    print(f"\n[2] 验证 DNA 结构完整性")
    vr = validate_dna(dna)
    print(f"    {vr.summary()}")
    if not vr:
        print("\n❌ DNA 模板本身有问题，请先修复。")
        return 1

    # 3. 渲染原始文本
    print(f"\n[3] 渲染原始文本")
    print(f"    ---")
    for line in dna.render().strip().split("\n"):
        print(f"    {line.strip()}")
    print(f"    ---")

    # 4. 批量生成 10 条变体
    print(f"\n[4] 批量生成 10 条变体（从备选池随机采样）")
    results = generate_variants(dna, count=10, validate=True)

    passed = 0
    failed = 0
    for r in results:
        val = r.validation
        ok = val.passed if val else True
        if ok:
            passed += 1
        else:
            failed += 1

        status = "✅" if ok else "❌"
        errors = "; ".join(val.errors) if val and val.errors else ""
        warnings = "; ".join(val.warnings) if val and val.warnings else ""

        print(f"\n    [{status}] 变体 #{r.index}")
        for line in r.text.strip().split("\n"):
            print(f"      {line.strip()}")
        if errors:
            print(f"      ⚠️  错误: {errors}")
        if warnings:
            print(f"      ⚡ 警告: {warnings}")

    print(f"\n[5] 汇总: {passed}/{passed + failed} 通过校验")

    # 5. 展示共指绑定正常工作
    print(f"\n[6] 共指绑定验证（取第一条变体检查）")
    if results:
        r0 = results[0]
        overrides = r0.overrides_used
        for edge in dna.relation_graph.coref_edges:
            vals = []
            for path in edge.slot_paths:
                sid, code = path.split(".", 1)
                vals.append(overrides.get(sid, {}).get(code, "?"))
            # 语义一致性检查：所有值要么相同，要么是 shorten_from 的短称派生
            full_path = edge.shorten_from
            full_val = None
            if full_path:
                f_sid, f_code = full_path.split(".", 1)
                full_val = overrides.get(f_sid, {}).get(f_code)
            if full_val:
                ok = True
                for v in vals:
                    if v != full_val and v != edge.short_form(full_val):
                        ok = False
                        break
            else:
                ok = len(set(vals)) == 1
            icon = "✅" if ok else "❌"
            print(f"    {icon} {edge.entity_name}: {' / '.join(vals)}  {'全称=' + full_val if full_val else ''}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())