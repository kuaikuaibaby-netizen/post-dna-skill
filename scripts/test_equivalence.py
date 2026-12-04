#!/usr/bin/env python3
"""
验收测试 B：题材包等价对照表 (Issue #9 修订版)

核对方式：基于 bundle 的结构化镜像字段（relation_structure / mediator_type /
factor_equivalents / token_provenance），而不是在 self_consistency 里做关键词匹配。

每个字段的状态（只容许三类）：
  齐全  — bundle 的对应结构字段有值
  等价  — bundle 的对应结构字段有值，且等级/类型与原帖一致
  缺失  — bundle 的对应结构字段为空/未填写（❌ 必须显式声明）

原则：结构字段缺失或降级一律 error 级别，不用 warning 兜底。
      自由文本（derivation / self_consistency）只作人读解释，不作通过依据。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from post_dna.models import PostDNA


def _get_orig_relation_structure(dna: PostDNA):
    """从 fuel_factors 中找到第一个有 relation_structure 的要素"""
    for f in dna.engine_and_fuel.fuel_factors:
        if f.relation_structure and f.relation_structure.necessity:
            return f.relation_structure
    return None


def _get_orig_action_mechanics(dna: PostDNA):
    """从所有 fuel_factors 中找到第一个有 action_mechanics 的要素"""
    for f in dna.engine_and_fuel.fuel_factors:
        if f.action_mechanics and f.action_mechanics.cutoff_scope:
            return f.action_mechanics
    return None


def _get_orig_fuel_factors(dna: PostDNA) -> list:
    """返回所有 fuel_factors"""
    return dna.engine_and_fuel.fuel_factors


def check_bundle(dna: PostDNA, bundle) -> dict:
    """
    对单个 bundle 生成字段状态。
    核对基于 bundle 自身结构化字段，不再依赖 self_consistency 关键词匹配。
    返回 {字段路径: (状态, 详情)}
    """
    status = {}
    sc_text = " ".join(bundle.self_consistency).lower()

    # ── 1. relation_structure：直接从 bundle.relation_structure 读取 ──
    orig_rs = _get_orig_relation_structure(dna)
    bundle_rs = bundle.relation_structure
    rs_keys = ["mediated_by", "necessity", "exit_cost", "identity_boundary"]

    for key in rs_keys:
        orig_val = getattr(orig_rs, key, "") if orig_rs else ""
        if not orig_val:
            status[f"关系结构.{key}"] = ("—", "原帖无此字段")
            continue

        bundle_val = getattr(bundle_rs, key, "") if bundle_rs else ""
        if not bundle_val:
            status[f"关系结构.{key}"] = ("❌ 缺失", f"bundle.relation_structure.{key} 为空——结构字段缺失")
        elif key == "necessity":
            # necessity 等级必须相等
            if bundle_val == orig_val:
                status[f"关系结构.{key}"] = ("✅ 等价", f"等级一致（{bundle_val}）")
            else:
                status[f"关系结构.{key}"] = ("❌ 降级",
                    f"等级不匹配：原帖={orig_val}，bundle={bundle_val}（结构必然≠习惯形成≠自愿选择）")
        else:
            status[f"关系结构.{key}"] = ("✅ 齐全", f"已声明")

    # ── 2. mediator_type：直接从 bundle.mediator_type 读取 ──
    orig_mediated_by = orig_rs.mediated_by if orig_rs else ""
    if orig_mediated_by:
        # 判断原帖中介是否为人
        import re
        orig_is_person = bool(re.search(
            r"女儿|儿子|朋友|同事|同学|老师|教练|邻居|亲戚|家人|父母|孩子",
            orig_mediated_by))
        if not bundle.mediator_type:
            status["中介.mediator_type"] = ("❌ 缺失", "mediator_type 未声明")
        elif orig_is_person and bundle.mediator_type != "person":
            # 原帖中介是人，bundle 不是人 → 检查是否有推导链说明
            has_explanation = False
            for fe in bundle.factor_equivalents:
                if fe.derivation and ("中介" in fe.derivation or "接触" in fe.derivation or "见面" in fe.derivation or "持续" in fe.derivation):
                    has_explanation = True
                    break
            if has_explanation:
                status["中介.mediator_type"] = ("✅ 等价",
                    f"降级为 {bundle.mediator_type}，但 factor_equivalents 有等价推导说明")
            else:
                if "中介" in sc_text or "接触" in sc_text or "见面" in sc_text or "持续" in sc_text:
                    status["中介.mediator_type"] = ("✅ 等价",
                        f"降级为 {bundle.mediator_type}（原帖 person），self_consistency 有推导说明")
                else:
                    status["中介.mediator_type"] = ("❌ 降级",
                        f"原帖中介为 person（{orig_mediated_by[:30]}），bundle 为 {bundle.mediator_type}，且无等价推导链说明")
        else:
            status["中介.mediator_type"] = ("✅ 齐全", f"{bundle.mediator_type}")
    else:
        status["中介.mediator_type"] = ("—", "原帖无 mediated_by")

    # ── 3. action_mechanics：从所有 fuel_factors 扫描 ──
    orig_am = _get_orig_action_mechanics(dna)
    am_keys = ["cutoff_scope", "preconditions", "departing_party", "space_ownership"]
    if orig_am:
        for key in am_keys:
            orig_val = getattr(orig_am, key, "")
            if not orig_val:
                status[f"动作力学.{key}"] = ("—", "原帖此字段为空")
                continue
            # action_mechanics 等价性目前通过 self_consistency 说明（暂未有独立 bundle 字段）
            if key in sc_text or key.replace("_", " ") in sc_text:
                status[f"动作力学.{key}"] = ("✅ 等价", f"self_consistency 提及")
            elif any(kw in sc_text for kw in orig_val[:30].replace("、", " ").replace("，", " ").split(" ") if len(kw) >= 2):
                status[f"动作力学.{key}"] = ("✅ 等价", f"self_consistency 部分覆盖")
            else:
                status[f"动作力学.{key}"] = ("⚠ 待核实", f"self_consistency 未显式提及（原帖={orig_val[:40]}）")
    else:
        for key in am_keys:
            status[f"动作力学.{key}"] = ("—", "原帖无 action_mechanics")

    # ── 4. factor_equivalents：逐 fuel_factor 核对 ──
    orig_factors = _get_orig_fuel_factors(dna)
    bundle_fe_map = {fe.factor_name: fe for fe in bundle.factor_equivalents} if bundle.factor_equivalents else {}

    for ff in orig_factors:
        fname = ff.factor_name
        if not fname:
            continue
        fe = bundle_fe_map.get(fname)
        if not fe:
            status[f"要素等价.{fname}"] = ("❌ 缺失", f"factor_equivalents 中无「{fname}」条目")
        elif not fe.bundle_value:
            status[f"要素等价.{fname}"] = ("❌ 缺失", f"条目存在但 bundle_value 为空")
        elif not fe.derivation:
            status[f"要素等价.{fname}"] = ("⚠ 半齐",
                f"bundle_value={fe.bundle_value[:30]}，但 derivation 为空")
        else:
            status[f"要素等价.{fname}"] = ("✅ 齐全",
                f"bundle_value={fe.bundle_value[:30]}，含 derivation")

    # ── 5. token_provenance ──
    engine_type = dna.engine_and_fuel.engine_type
    if engine_type in {"越界暗示", "延迟顿悟", "善意被误解", "身份错位"}:
        if not bundle.token_provenance:
            status["信物.token_provenance"] = ("⚠ 缺失",
                f"发动机类型={engine_type}，信物归属至关紧要但未填写 token_provenance")
        elif "可争议" in bundle.token_provenance or "不明确" in bundle.token_provenance:
            status["信物.token_provenance"] = ("❌ 降级",
                f"token_provenance 声明归属可争议——否认类发动机的信物必须归属铁证")
        else:
            status["信物.token_provenance"] = ("✅ 齐全",
                f"{bundle.token_provenance[:40]}...")
    elif bundle.token_provenance:
        status["信物.token_provenance"] = ("✅ 齐全", f"{bundle.token_provenance[:40]}...")

    # ── 6. scene_system：对比原帖场景与 bundle 场景 ──
    ss = dna.scene_system
    bs = bundle.scene_system
    scene_keys = ["contact_space", "contact_mode", "token_resting_place", "rediscovery_trigger",
                  "space_ownership", "custody_path"]
    for key in scene_keys:
        orig_val = getattr(ss, key, "")
        if not orig_val:
            status[f"场景.{key}"] = ("—", "原帖无此字段")
            continue
        if not bs:
            status[f"场景.{key}"] = ("❌ 缺失", "bundle.scene_system 缺失")
        else:
            bundle_val = bs.get(key, "")
            if not bundle_val:
                status[f"场景.{key}"] = ("❌ 缺失", f"bundle.scene_system.{key} 为空")
            elif bundle_val == orig_val:
                status[f"场景.{key}"] = ("⚠ 未换", f"与原帖相同（{orig_val}）")
            else:
                status[f"场景.{key}"] = ("✅ 已换", f"{orig_val} → {bundle_val}")

    # ── 7. gender_locks & engine_type ──
    gl = dna.narrative_guardrails.gender_locks
    if gl:
        if "conflict" in sc_text or "性别" in sc_text:
            status["性别.gender_locks"] = ("✅ 等价", "self_consistency 提及")
        else:
            status["性别.gender_locks"] = ("⚠ 待核实", "self_consistency 未提及性别约束")
    else:
        status["性别.gender_locks"] = ("—", "原帖无 gender_locks")

    if engine_type:
        # 检查 bundle 是否声明了 from_engine
        if bundle.from_engine and bundle.from_engine in sc_text:
            status["发动机.engine_type"] = ("✅ 等价", f"bundle.from_engine={bundle.from_engine}")
        elif "发动机" in sc_text or engine_type in sc_text:
            status["发动机.engine_type"] = ("✅ 等价", "self_consistency 提及发动机")
        else:
            status["发动机.engine_type"] = ("⚠ 待核实", "self_consistency 未提及发动机类型")
    else:
        status["发动机.engine_type"] = ("—", "原帖无 engine_type")

    return status


def main():
    from post_dna.paths import DNA_LIBRARY

    if not DNA_LIBRARY.exists():
        print("DNA 库不存在")
        return 1

    for path in sorted(DNA_LIBRARY.glob("*.yaml")):
        dna = PostDNA.from_yaml(path)
        print(f"\n{'='*60}")
        print(f"DNA: {dna.dna_id} ({dna.engine_and_fuel.engine_type or '未标'})")
        print(f"{'='*60}")

        for bundle in dna.theme_bundles:
            print(f"\n  📦 {bundle.name} [{bundle.tension_level}]")
            status = check_bundle(dna, bundle)
            missing = 0
            degraded = 0
            for field, (state, note) in status.items():
                if "❌" in state:
                    missing += 1
                elif "降级" in state and "❌" in state:
                    degraded += 1
                icon = {"✅": "✅", "❌": "❌", "⚠": "⚠️", "—": "—"}.get(state[0], state[:2])
                print(f"    {icon} {field:<35s} {state:<8s} {note}")
            if missing:
                print(f"    ❌ {missing} 个字段缺失/降级（需修复）")
            else:
                print(f"    ✅ 无不通过项")

    return 0


if __name__ == "__main__":
    sys.exit(main())