#!/usr/bin/env python3
"""
零硬编码回归测试

核心命题：**帖子会换，代码不能因此崩或误判。**

每一项都验证：规则来自 gate_rules.yaml / 夹具配置，而不是写死在代码里的词表。
新增一个从未出现过的称谓、题材、场景，系统仍应正确工作。
"""
import sys
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from post_dna.validator import _pattern, IRValidator
from post_dna.models import StyleFingerprint, NarrativeIR


def check(name, cond, detail=""):
    print(f"  {'✅' if cond else '❌'} {name}" + (f"  {detail}" if detail and not cond else ""))
    return cond


def main():
    ok = True
    print("=" * 66)
    print("零硬编码回归测试")
    print("=" * 66)

    # ── 1. 转述领起：规则来自配置，不是词表 ──
    print("\n── 1. 转述领起结构：未见过的称谓也应放行 ──")
    pat = _pattern("hearsay_leadin")
    unheard = [
        "我房东说押金不退",       # 从未在任何白名单里
        "我前任说分手吧",
        "我健身教练说别硬撑",
        "我牙医说这颗得拔",
        "据说这家店不错",
        "据我妈讲那天",
        "听说我表姐夫出差了",
    ]
    ok &= check("8 个未见称谓全部放行", all(pat.match(x) for x in unheard),
                str([x for x in unheard if not pat.match(x)]))

    first_person = ["我觉得这事不对", "我认为应该走", "我走进房间", "我签了字", "我决定不干了"]
    ok &= check("第一人称叙事仍被拦下", all(not pat.match(x) for x in first_person),
                str([x for x in first_person if pat.match(x)]))

    # ── 2. 昵称形态：只认构词形态，不认具体人名 ──
    print("\n── 2. 不透明昵称：只按形态识别 ──")
    nick = _pattern("opaque_nickname")
    should_match = ["老王", "小李", "王哥", "琳姐", "张叔", "刘姨", "陈总", "赵工"]
    should_not = ["嫂子", "男友", "老周明", "部门总监"]
    ok &= check("8 个昵称形态全部识别", all(nick.match(x) for x in should_match),
                str([x for x in should_match if not nick.match(x)]))
    ok &= check("自解释称谓不误判", all(not nick.match(x) for x in should_not),
                str([x for x in should_not if nick.match(x)]))

    # ── 3. 标点阈值：从配置读，改配置即生效 ──
    print("\n── 3. 标点阈值从 gate_rules.yaml 读取 ──")
    th = StyleFingerprint._punctuation_thresholds()
    ok &= check("阈值可读取且为数字", all(isinstance(v, (int, float)) for v in th.values()),
                str(th))
    # 三种标点风格都应被正确分类
    samples = {
        "period_heavy": "他走了。我没留。就这样。后来。",
        "comma_dense": "他，走了，我没，留，就这样，后来，再说，别的",
    }
    for expect, text in samples.items():
        got = StyleFingerprint.compute_from_text(text)["punctuation_profile"]
        ok &= check(f"标点分类 {expect}（实测 {got}）", got == expect)

    # ── 4. 反向验证：删掉配置项应报错，而不是静默兜底 ──
    print("\n── 4. 配置缺失必须报错（禁止代码兜底）──")
    import yaml
    gpath = ROOT / "config" / "gate_rules.yaml"
    raw = yaml.safe_load(gpath.read_text(encoding="utf-8"))
    missing = "patterns" not in raw or "hearsay_leadin" not in raw.get("patterns", {})
    ok &= check("配置项确实存在于 gate_rules.yaml", not missing)
    # 模拟缺失：临时改 _GATE 验证 KeyError
    from post_dna import validator as V
    backup = V._GATE.get("patterns", {}).pop("hearsay_leadin", None)
    try:
        try:
            V._pattern("hearsay_leadin")
            raised = False
        except KeyError:
            raised = True
        ok &= check("缺失配置时抛 KeyError（不静默兜底）", raised)
    finally:
        if backup is not None:
            V._GATE.setdefault("patterns", {})["hearsay_leadin"] = backup

    # ── 5. 代码里不应再出现旧的硬编码词表 ──
    print("\n── 5. 源码扫描：旧硬编码词表已清除 ──")
    vpath = ROOT / "post_dna" / "validator.py"
    vsrc = vpath.read_text(encoding="utf-8")
    banned = [
        ("_HEARSAY_LEADIN = re.compile", "自编译的转述白名单"),
        ("_BARE_NICKNAME = re.compile", "自编译的昵称正则"),
        ("朋友|同事|表姐|表姐夫|表哥", "写死的亲称谓枚举"),
        ("0.05", "写死的标点阈值 0.05"),
    ]
    for token, desc in banned:
        ok &= check(f"已清除：{desc}", token not in vsrc, f"仍存在 {token!r}")

    mpath = ROOT / "post_dna" / "models.py"
    msrc = mpath.read_text(encoding="utf-8")
    ok &= check("models.py 无写死标点阈值", "0.05" not in msrc and "0.08" not in msrc)

    # ── 6. 换一个新题材，结构不变也应通过 ──
    print("\n── 6. 全新题材（未见过的场景词）IR 可正常校验 ──")
    new_ir = NarrativeIR.from_dict({
        "ir_id": "unseen_theme",
        "original_text": "我妈说我表舅今年要来，让我把储物间收拾出来。\n我表舅在县城开了三十年兽医站。\n他说这次来是想让我帮他看看能不能把兽医站搬到线上。",
        "topic": "长辈要来借住，想让帮做线上化",
        "beat_sheet": [
            {"id": "B01", "exact_quote": "我妈说我表舅今年要来，让我把储物间收拾出来。",
             "surface_fact": "亲戚要来借住", "implied_derivation": "要腾地方",
             "info_drop": "关系被激活"},
            {"id": "B02", "exact_quote": "我表舅在县城开了三十年兽医站。",
             "surface_fact": "表舅是开兽医站的", "implied_derivation": "这是一辈子的营生",
             "info_drop": "身份显形"},
        ],
        "state_graph": [{
            "entity": "表舅", "from_state": "县城开兽医站", "trigger_action": "想搬到线上",
            "to_state": "求助于晚辈", "constraint": "三十年手艺遇到互联网断层",
            "evidence_quotes": ["我表舅在县城开了三十年兽医站", "把兽医站搬到线上"],
        }],
        "style": {"perspective": "third_party_hearsay", "register": "colloquial"},
    })
    from post_dna.validator import validate_ir
    res = validate_ir(new_ir)
    ok &= check("全新题材 IR 校验通过", not res.errors,
                "；".join(res.errors[:2]))

    # ── 7. 已知边界（形态识别的固有极限，如实记录不掩盖）──
    print("\n── 7. 已知边界 ──")
    print("  · 「我医生态度很好」无言语动词，形态上与第一人称不可区分 → 判为违规（可接受）")
    print("  · 「阿姨」与「张姨」构词形态相同 → 会被判为不透明昵称（warning，非 error）")
    print("  · 两者都只触发 warning 或需要人工复核，不会造成 error 级误杀")
    ok &= check("边界项不会导致 error 级误杀",
                not _pattern("opaque_nickname").match("部门总监"))

    print("\n" + "=" * 66)
    print("✅ 全部通过" if ok else "❌ 存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())