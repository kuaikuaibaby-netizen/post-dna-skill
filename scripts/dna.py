#!/usr/bin/env python3
"""
dna.py — post-dna-skill CLI

四个命令，对应 SOP 里的四步：
  validate-ir    <ir.json>                              校验拆解产物
  validate-draft <draft.txt> --ir <ir.json> [--blueprint <bp.json>]
                                                        校验改编稿
  prompt         <step1|step2|step3|step4>              输出步骤 prompt
  paths                                                 显示配置路径

用法示例：
  python scripts/dna.py validate-ir   tests/fixture_scarf.json
  python scripts/dna.py validate-draft tests/draft.txt --ir tests/fixture_scarf.json \\
                                     --blueprint tests/blueprint.json
  python scripts/dna.py prompt step2
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def emit(obj: dict):
    """统一 JSON 输出"""
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def fail(msg: str, code: int = 1):
    emit({"ok": False, "error": msg})
    sys.exit(code)


# ── 命令实现 ──

def cmd_paths(args) -> int:
    from post_dna.paths import CONFIG_DIR, PROMPTS_DIR
    emit({
        "ok": True,
        "root": str(ROOT),
        "config_dir": str(CONFIG_DIR),
        "gate_rules": str(CONFIG_DIR / "gate_rules.yaml"),
        "prompts_dir": str(PROMPTS_DIR / "ir"),
        "steps": ["step1_deconstruct_ir.md", "step2_map_blueprint.md",
                  "step3_draft_from_blueprint.md", "step4_blind_reader_test.md"],
    })
    return 0


def cmd_validate_ir(args) -> int:
    from post_dna.models import NarrativeIR
    from post_dna.validator import validate_ir

    path = Path(args.ir_file).expanduser()
    if not path.exists():
        fail(f"文件不存在: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        fail(f"JSON 解析失败: {e}")

    ir = NarrativeIR.from_dict(data)
    result = validate_ir(ir)
    emit({
        "ok": not result.errors,
        "ir_id": ir.ir_id,
        "errors": result.errors,
        "warnings": result.warnings,
        "summary": {
            "beats": len(ir.beat_sheet),
            "entities": len(ir.entities),
            "state_transitions": len(ir.state_graph),
            "particles": len(ir.particles),
            "relations": len(ir.relations),
            "surface_motifs": len(ir.surface_motifs),
        },
    })
    return 0 if not result.errors else 1


def cmd_validate_draft(args) -> int:
    from post_dna.models import NarrativeIR, AdaptationBlueprint
    from post_dna.validator import validate_adapted_post

    draft_path = Path(args.draft_file).expanduser()
    ir_path = Path(args.ir_file).expanduser()
    if not draft_path.exists():
        fail(f"草稿不存在: {draft_path}")
    if not ir_path.exists():
        fail(f"IR 不存在: {ir_path}")

    draft = draft_path.read_text(encoding="utf-8")
    try:
        ir = NarrativeIR.from_dict(json.loads(ir_path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as e:
        fail(f"IR JSON 解析失败: {e}")

    blueprint = None
    if args.blueprint_file:
        bp_path = Path(args.blueprint_file).expanduser()
        if not bp_path.exists():
            fail(f"Blueprint 不存在: {bp_path}")
        try:
            blueprint = AdaptationBlueprint.from_dict(
                json.loads(bp_path.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            fail(f"Blueprint JSON 解析失败: {e}")

    result = validate_adapted_post(draft, ir, blueprint)

    lines = [ln.strip() for ln in draft.strip().split("\n") if ln.strip()]
    lengths = [len(ln) for ln in lines]
    out = {
        "ok": not result.errors,
        "ir_id": ir.ir_id,
        "errors": result.errors,
        "warnings": result.warnings,
        "draft_stats": {
            "sentences": len(lines),
            "lengths": lengths,
            "avg": round(sum(lengths) / len(lengths), 1) if lengths else 0,
        },
        "source_stats": {
            "sentences": len(ir.style.sentence_lengths),
            "avg": ir.style.avg_sentence_chars,
        },
    }
    if blueprint is not None:
        out["particles"] = [
            {
                "id": x.source_id,
                "anchors": x.anchor_tokens,
                "landed": all(t in draft for t in x.anchor_tokens) if x.anchor_tokens else None,
            }
            for x in blueprint.mapped_particles
        ]
        out["entities"] = [
            {
                "name": e.name,
                "role": e.structural_role,
                "anchor": e.intro_anchor,
                "present": (e.intro_anchor in draft) or not e.intro_anchor,
            }
            for e in blueprint.entities
        ]
    emit(out)
    return 0 if not result.errors else 1


def cmd_rank_drafts(args) -> int:
    """System-1 候选草稿排序。

    只做相对排序：决定哪几版送入 Step 4 盲审，不做绝对 pass/fail。
    小模型校准差（Laya ECE 0.130），绝对分会误杀——围巾真爆款在它这里只有 15.8/40。
    """
    from post_dna.system1 import System1Client

    client = System1Client.from_config()

    if args.health:
        emit({"ok": client.healthy(), "backend": client.backend, "endpoint": client.endpoint})
        return 0

    items = []
    for d in args.drafts:
        path = Path(d).expanduser()
        if not path.exists():
            fail(f"草稿不存在: {path}")
        items.append((path.stem, path.read_text(encoding="utf-8")))

    ranked = client.rank(items)
    degenerate = ranked[0]["degenerate"] if ranked else False

    emit({
        "ok": not degenerate and not any(x.get("error") for x in ranked),
        "backend": client.backend,
        "spread": ranked[0]["spread"] if ranked else 0,
        "degenerate": degenerate,
        "note": (
            "离散度过低：本批样本上该后端没有分辨力，排序结果不可用"
            if degenerate else "按总分降序"
        ),
        "ranking": [
            {"rank": i + 1, "name": x["name"], "total": round(x["total"], 2),
             "error": x["error"]}
            for i, x in enumerate(ranked)
        ],
    })
    return 0 if not degenerate else 1


def cmd_genres(args) -> int:
    from post_dna.models import load_genres
    genres = load_genres()
    emit({
        "ok": True,
        "count": len(genres),
        "genres": {
            k: {
                "label": v.get("label", ""),
                "required": v.get("required", []),
                "optional": v.get("optional", []),
                "uses": v.get("uses", []),
            }
            for k, v in genres.items()
        },
    })
    return 0


def cmd_prompt(args) -> int:
    from post_dna.paths import PROMPTS_DIR
    name_map = {
        "step0": "step0_route_genre.md",
        "step1": "step1_deconstruct_ir.md",
        "step2": "step2_map_blueprint.md",
        "step3": "step3_draft_from_blueprint.md",
        "step4": "step4_blind_reader_test.md",
    }
    fname = name_map.get(args.step)
    if not fname:
        fail(f"未知步骤 {args.step}，可选: {list(name_map)}")
    path = PROMPTS_DIR / "ir" / fname
    if not path.exists():
        fail(f"prompt 不存在: {path}")
    print(path.read_text(encoding="utf-8"))
    return 0


# ── argparse ──

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dna.py",
        description="post-dna-skill — 通用叙事 IR 拆解与跨题材改编",
    )
    parser.add_argument("--debug", action="store_true", help="异常时打印堆栈")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("paths", help="显示配置路径")
    p.set_defaults(func=cmd_paths)

    p = sub.add_parser("validate-ir", help="校验 NarrativeIR JSON")
    p.add_argument("ir_file")
    p.set_defaults(func=cmd_validate_ir)

    p = sub.add_parser("validate-draft", help="校验改编稿")
    p.add_argument("draft_file")
    p.add_argument("--ir", dest="ir_file", required=True, help="源 IR JSON")
    p.add_argument("--blueprint", dest="blueprint_file", default=None,
                   help="改编蓝图 JSON（提供后校验粒子落地与角色锚定）")
    p.set_defaults(func=cmd_validate_draft)

    p = sub.add_parser("rank-drafts", help="用 System-1 给候选草稿排序")
    p.add_argument("drafts", nargs="+", help="草稿文件路径（可多个）")
    p.add_argument("--health", action="store_true", help="仅探测后端可用性")
    p.set_defaults(func=cmd_rank_drafts)

    p = sub.add_parser("genres", help="列体裁路由表")
    p.set_defaults(func=cmd_genres)

    p = sub.add_parser("prompt", help="输出步骤 prompt")
    p.add_argument("step", choices=["step0", "step1", "step2", "step3", "step4"])
    p.set_defaults(func=cmd_prompt)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except SystemExit:
        raise
    except Exception as exc:
        if args.debug:
            raise
        fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.exit(main())