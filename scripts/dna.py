#!/usr/bin/env python3
"""
post-dna skill CLI — 统一入口，独立于 agent-source

用法:
  python3 scripts/dna.py paths
  python3 scripts/dna.py library
  python3 scripts/dna.py show scarf_regret_v1
  python3 scripts/dna.py report scarf_regret_v1
  python3 scripts/dna.py validate scarf_regret_v1
  python3 scripts/dna.py generate scarf_regret_v1 -n 10 --seed 7 --only-passed
  python3 scripts/dna.py deconstruct --file post.txt --save
  python3 scripts/dna.py save dna.json --dry-run
  python3 scripts/dna.py prompt
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# 确保 skill 根在 sys.path 上
_SKILL_ROOT = Path(__file__).resolve().parent.parent
if str(_SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(_SKILL_ROOT))

from post_dna.paths import DNA_LIBRARY, PROMPTS_DIR, CONFIG_DIR, ensure_dirs
from post_dna.models import PostDNA
from post_dna.validator import Validator, ValidationResult, validate_dna
from post_dna.generator import Generator
from post_dna.deconstructor import (
    deconstruct_post_async,
    load_system_prompt,
    load_repair_prompt,
)

DNA_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

# ═══════════════════════════════════════════════════════════════════════════════
# 输出
# ═══════════════════════════════════════════════════════════════════════════════


def emit(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def fail(message: str, code: int = 1, **extra: Any) -> None:
    emit({"ok": False, "error": message, **extra})
    raise SystemExit(code)


def validation_dict(result: Any) -> dict:
    return {"passed": bool(result), "errors": list(result.errors), "warnings": list(result.warnings)}


def alignment_list(dna: Any) -> list[dict]:
    return [
        {"sentence_id": sid, "passed": ok, "detail": detail}
        for sid, ok, detail in dna.verify_all_alignments()
    ]


def require_valid(dna: Any, what: str = "DNA") -> tuple[Any, list[dict]]:
    result = validate_dna(dna)
    align = alignment_list(dna)
    if align and not all(item["passed"] for item in align):
        for item in align:
            if not item["passed"]:
                result.add_error(f"{item['sentence_id']} 逐词对齐失败：{item['detail']}")
    if not result:
        fail(
            f"{what} 校验未通过",
            errors=result.errors,
            warnings=result.warnings,
            alignment=align,
        )
    return result, align


# ═══════════════════════════════════════════════════════════════════════════════
# DNA 加载
# ═══════════════════════════════════════════════════════════════════════════════


def load_dna(target: str) -> PostDNA:
    path = Path(target).expanduser()
    if path.is_file():
        try:
            return PostDNA.from_yaml(path)
        except Exception as exc:
            fail(f"读取 YAML 失败: {path}: {exc}", code=2)

    ensure_dirs()
    if not DNA_LIBRARY.exists():
        fail(f"DNA 库不存在: {DNA_LIBRARY}", code=2)

    for candidate in sorted(DNA_LIBRARY.glob("*.yaml")):
        try:
            dna = PostDNA.from_yaml(candidate)
        except Exception:
            continue
        if dna.dna_id == target or candidate.stem == target:
            return dna

    available = sorted(p.stem for p in DNA_LIBRARY.glob("*.yaml"))
    fail(f"找不到 DNA: {target}", code=2, available=available)


# ═══════════════════════════════════════════════════════════════════════════════
# 命令
# ═══════════════════════════════════════════════════════════════════════════════


def cmd_paths(args: argparse.Namespace) -> int:
    try:
        from post_dna.llm_client import _load_env
        _load_env()
    except Exception:
        pass
    emit({
        "ok": True,
        "skill_root": str(_SKILL_ROOT),
        "config_dir": str(CONFIG_DIR),
        "dna_library": str(DNA_LIBRARY),
        "prompts_dir": str(PROMPTS_DIR),
        "python": sys.executable,
        "api_key_configured": bool(os.getenv("CCS_CODING_API_KEY")),
    })
    return 0


def cmd_library(args: argparse.Namespace) -> int:
    ensure_dirs()
    items: list[dict] = []
    if DNA_LIBRARY.exists():
        for path in sorted(DNA_LIBRARY.glob("*.yaml")):
            try:
                dna = PostDNA.from_yaml(path)
            except Exception as exc:
                items.append({"file": path.name, "id": path.stem, "valid": False, "error": str(exc)})
                continue
            result = validate_dna(dna)
            items.append({
                "id": dna.dna_id, "file": path.name, "topic": dna.topic,
                "sentences": len(dna.sentences),
                "slots": sum(len(s.slots) for s in dna.sentences),
                "valid": bool(result), "errors": result.errors[:5],
            })
    emit({"ok": True, "count": len(items), "templates": items})
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    dna = load_dna(args.dna)
    if args.yaml:
        print(dna.to_yaml())
        return 0
    if args.report:
        print(dna.alignment_report())
        return 0

    result = validate_dna(dna)
    align = alignment_list(dna)
    ok = bool(result) and all(item["passed"] for item in align)
    payload: dict = {
        "ok": ok, "dna_id": dna.dna_id, "topic": dna.topic,
        "sentences": len(dna.sentences),
        "validation": validation_dict(result),
        "alignment": align,
        "alignment_all_passed": all(item["passed"] for item in align),
        "dna": dna.to_dict(),
    }
    if not args.no_yaml:
        payload["yaml"] = dna.to_yaml()
    emit(payload)
    return 0 if ok else 1


def cmd_report(args: argparse.Namespace) -> int:
    dna = load_dna(args.dna)
    if args.json:
        emit({
            "ok": all(item["passed"] for item in alignment_list(dna)),
            "dna_id": dna.dna_id,
            "report": dna.alignment_report(),
            "alignment": alignment_list(dna),
        })
    else:
        print(dna.alignment_report())
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    dna = load_dna(args.dna)
    result = validate_dna(dna)
    align = alignment_list(dna)

    sample: dict = {}
    try:
        gen = Generator(dna, random_seed=args.seed)
        g = gen.generate_one()
        sample = {
            "text": g.text,
            "validation": validation_dict(g.validation),
            "overrides_used": g.overrides_used,
        }
    except Exception as exc:
        sample = {"error": str(exc)}

    align_ok = all(item["passed"] for item in align)
    sample_ok = sample.get("validation", {}).get("passed", False)
    ok = bool(result) and align_ok and sample_ok
    emit({
        "ok": ok, "dna_id": dna.dna_id,
        "dna_validation": validation_dict(result),
        "alignment_all_passed": align_ok,
        "alignment": align, "sample": sample,
    })
    return 0 if ok else 1


def parse_overrides(raw: str | None) -> dict[str, dict[str, str]] | None:
    if not raw:
        return None
    if raw.startswith("@"):
        raw = Path(raw[1:]).expanduser().read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("overrides 必须是 {句子ID: {槽位: 值}} 的 JSON 对象")
    for sid, slots in data.items():
        if not isinstance(slots, dict):
            raise ValueError(f"overrides[{sid}] 必须是对象")
        for code, value in slots.items():
            if not isinstance(value, str):
                raise ValueError(f"overrides[{sid}][{code}] 必须是字符串")
    return data


def cmd_generate(args: argparse.Namespace) -> int:
    dna = load_dna(args.dna)
    if not 1 <= args.count <= 200:
        fail("--count 必须在 1..200 之间", code=2)
    try:
        overrides = parse_overrides(args.overrides)
    except Exception as exc:
        fail(f"--overrides 解析失败: {exc}", code=2)

    gen = Generator(dna, random_seed=args.seed)
    results = gen.generate_many(count=args.count, base_overrides=overrides, validate=True)

    variants = []
    for item in results:
        passed = bool(item.validation) if item.validation else False
        if args.only_passed and not passed:
            continue
        row = {
            "index": item.index, "text": item.text, "passed": passed,
            "errors": item.validation.errors if item.validation else [],
            "warnings": item.validation.warnings if item.validation else [],
        }
        if args.include_overrides:
            row["overrides_used"] = item.overrides_used
        variants.append(row)

    passed_count = sum(1 for item in results if item.validation and bool(item.validation))
    ok = len(variants) > 0 and all(row["passed"] for row in variants)
    payload = {
        "ok": ok, "dna_id": dna.dna_id,
        "requested": args.count, "returned": len(variants),
        "passed": passed_count, "all_passed": passed_count == len(results),
        "variants": variants,
    }
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        payload["out"] = str(out)
    emit(payload)
    return 0 if payload["ok"] else 1


# ═══════════════════════════════════════════════════════════════════════════════
# deconstruct / save / prompt
# ═══════════════════════════════════════════════════════════════════════════════


def read_post_text(args: argparse.Namespace) -> str:
    if args.file:
        path = Path(args.file).expanduser()
        if not path.is_file():
            fail(f"帖子文件不存在: {path}", code=2)
        return path.read_text(encoding="utf-8")
    if args.text and args.text != "-":
        return args.text
    if not sys.stdin.isatty():
        return sys.stdin.read()
    fail("没有帖子文本：用 --file、位置参数或 stdin 传入", code=2)


def cmd_deconstruct(args: argparse.Namespace) -> int:
    text = read_post_text(args).strip()
    if not text:
        fail("帖子文本为空", code=2)

    key_configured = bool(os.getenv("CCS_CODING_API_KEY"))
    if not key_configured:
        fail(
            "缺少 CCS_CODING_API_KEY，无法调用拆解 LLM。"
            "在 .env 中配置，或让 agent 按 `dna.py prompt` 产出 JSON，再用 `dna.py save` 入库。",
            code=2,
            hint="无 API key 时使用 prompt + save 工作流",
        )

    try:
        dna, result = asyncio.run(deconstruct_post_async(text))
    except KeyboardInterrupt:
        fail("已中断", code=130)
    except Exception as exc:
        fail(f"拆解异常: {exc}", code=1)

    if dna is None:
        fail("拆解失败：未得到可用 DNA", errors=result.errors, warnings=result.warnings)

    align = alignment_list(dna)
    align_ok = all(item["passed"] for item in align)
    valid = bool(result) and align_ok

    payload: dict = {
        "ok": valid, "dna_id": dna.dna_id, "topic": dna.topic,
        "validation": validation_dict(result),
        "alignment_all_passed": align_ok, "alignment": align,
    }

    if args.save:
        if not valid:
            payload["saved"] = None
            payload["save_error"] = "校验未通过"
        else:
            ensure_dirs()
            dest = DNA_LIBRARY / f"{dna.dna_id}.yaml"
            dna.to_yaml(dest)
            payload["saved"] = str(dest)
    elif args.out:
        dest = Path(args.out).expanduser()
        dna.to_yaml(dest)
        payload["out"] = str(dest)

    if not args.no_yaml:
        payload["yaml"] = dna.to_yaml()

    emit(payload)
    return 0 if valid else 1


def cmd_save(args: argparse.Namespace) -> int:
    if args.input:
        path = Path(args.input).expanduser()
        if not path.is_file():
            fail(f"输入文件不存在: {path}", code=2)
        raw = path.read_text(encoding="utf-8")
        suffix = path.suffix
    elif not sys.stdin.isatty():
        raw = sys.stdin.read()
        suffix = ".json"
    else:
        fail("没有输入：用位置参数或 stdin 传入 JSON/YAML", code=2)

    try:
        if suffix.lower() in {".yaml", ".yml"}:
            import yaml
            data = yaml.safe_load(raw)
        else:
            data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("dna"), dict):
            data = data["dna"]
        if not isinstance(data, dict):
            raise ValueError("输入必须是 PostDNA 对象")
        dna = PostDNA.from_dict(data)
    except Exception as exc:
        fail(f"解析 DNA 失败: {exc}", code=2)

    if not dna.dna_id:
        fail("dna_id 不能为空", code=2)
    if not DNA_ID_RE.match(dna.dna_id):
        fail(f"dna_id 非法: {dna.dna_id}", code=2)

    result, align = require_valid(dna)

    if args.dry_run:
        emit({
            "ok": True, "dry_run": True, "dna_id": dna.dna_id,
            "validation": validation_dict(result),
            "alignment_all_passed": all(item["passed"] for item in align),
            "yaml": dna.to_yaml(),
        })
        return 0

    ensure_dirs()
    dest = Path(args.out).expanduser() if args.out else DNA_LIBRARY / f"{dna.dna_id}.yaml"
    existed = dest.exists()
    dna.to_yaml(dest)
    emit({
        "ok": True, "dna_id": dna.dna_id, "file": str(dest),
        "overwrote": existed, "validation": validation_dict(result),
        "alignment_all_passed": all(item["passed"] for item in align),
    })
    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    system_prompt = load_system_prompt()
    repair_prompt = load_repair_prompt()
    if args.json:
        emit({"ok": True, "system_prompt": system_prompt, "repair_prompt": repair_prompt})
    elif args.repair:
        print(repair_prompt)
    else:
        print(system_prompt)
    return 0


# ═══════════════════════════════════════════════════════════════════════════════
# argparse
# ═══════════════════════════════════════════════════════════════════════════════


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dna.py",
        description="Post DNA skill CLI：拆解爆款帖、生成变体、四道防线校验。",
    )
    parser.add_argument("--debug", action="store_true", help="异常时输出完整 traceback")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("paths", help="显示路径和 API key 状态")
    p.set_defaults(func=cmd_paths)

    p = sub.add_parser("library", help="列出 DNA 库")
    p.set_defaults(func=cmd_library)

    p = sub.add_parser("show", help="查看单个 DNA（JSON）")
    p.add_argument("dna", help="dna_id 或 YAML 文件路径")
    p.add_argument("--yaml", action="store_true")
    p.add_argument("--report", action="store_true")
    p.add_argument("--no-yaml", action="store_true")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("report", help="输出 raw ↔ template ↔ align 对齐报告")
    p.add_argument("dna", help="dna_id 或 YAML 文件路径")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("validate", help="校验 DNA 结构 + 对齐 + 生成样本")
    p.add_argument("dna")
    p.add_argument("--seed", type=int, default=None)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("generate", help="批量生成变体")
    p.add_argument("dna")
    p.add_argument("-n", "--count", type=int, default=10)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--overrides")
    p.add_argument("--only-passed", action="store_true")
    p.add_argument("--include-overrides", action="store_true")
    p.add_argument("--out")
    p.set_defaults(func=cmd_generate)

    p = sub.add_parser("deconstruct", help="LLM 拆解帖子为 DNA")
    p.add_argument("text", nargs="?")
    p.add_argument("--file")
    p.add_argument("--save", action="store_true")
    p.add_argument("--out")
    p.add_argument("--no-yaml", action="store_true")
    p.set_defaults(func=cmd_deconstruct)

    p = sub.add_parser("save", help="校验并保存 DNA JSON/YAML 到 dna_library")
    p.add_argument("input", nargs="?")
    p.add_argument("--out")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("prompt", help="输出拆解 prompt")
    p.add_argument("--repair", action="store_true")
    p.add_argument("--json", action="store_true")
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
        fail(f"{type(exc).__name__}: {exc}", code=1)


if __name__ == "__main__":
    sys.exit(main())