#!/usr/bin/env python3
"""
post-dna skill CLI — 统一入口，包装 agent_source/post_dna 模块。

设计原则：
  - 不在本脚本里复制业务逻辑；所有生成/校验/拆解都调用 post_dna 模块。
  - 默认输出 JSON（agent 友好），report/prompt/show --yaml 输出纯文本。
  - 校验不通过时以非 0 退出码结束，绝不“兜底放行”。

用法：
  python3 dna.py paths
  python3 dna.py library
  python3 dna.py show scarf_regret_v1
  python3 dna.py report scarf_regret_v1
  python3 dna.py validate scarf_regret_v1
  python3 dna.py generate scarf_regret_v1 -n 10 --seed 7 --only-passed
  python3 dna.py deconstruct --file post.txt --save
  python3 dna.py save dna.json --dry-run
  python3 dna.py prompt
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any


DEFAULT_ROOT = Path("/home/lichao/tools/agent-source")
DNA_ID_RE = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"


# ═══════════════════════════════════════════════════════════════════════════════
# 定位仓库根 + 导入模块
# ═══════════════════════════════════════════════════════════════════════════════


def find_repo_root(explicit: str | None = None) -> Path | None:
    """按优先级定位包含 agent_source/post_dna 的仓库根。"""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.getenv("POST_DNA_ROOT"):
        candidates.append(Path(os.environ["POST_DNA_ROOT"]))

    here = Path(__file__).resolve()
    candidates.extend([here, *here.parents])

    cwd = Path.cwd().resolve()
    candidates.extend([cwd, *cwd.parents])
    candidates.append(DEFAULT_ROOT)

    seen: set[Path] = set()
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        if (candidate / "agent_source" / "post_dna" / "models.py").is_file():
            return candidate
    return None


_REPO_ROOT: Path | None = None


def repo_root() -> Path:
    global _REPO_ROOT
    if _REPO_ROOT is None:
        root = find_repo_root()
        if root is None:
            fail(
                "找不到 agent_source/post_dna 所在仓库。"
                "请设置环境变量 POST_DNA_ROOT=/path/to/agent-source，"
                "或使用 --root 指定。",
                code=2,
            )
        _REPO_ROOT = root
        sys.path.insert(0, str(root))
    return _REPO_ROOT


def dna_modules():
    """延迟导入，确保 sys.path 已就绪。"""
    repo_root()
    from agent_source.paths import DNA_LIBRARY, PROMPTS_DIR  # noqa: WPS433
    from agent_source.post_dna.models import PostDNA  # noqa: WPS433
    from agent_source.post_dna.validator import validate_dna  # noqa: WPS433
    from agent_source.post_dna.generator import Generator  # noqa: WPS433
    from agent_source.post_dna.deconstructor import (  # noqa: WPS433
        deconstruct_post_async,
        load_system_prompt,
        load_repair_prompt,
    )

    return {
        "DNA_LIBRARY": DNA_LIBRARY,
        "PROMPTS_DIR": PROMPTS_DIR,
        "PostDNA": PostDNA,
        "validate_dna": validate_dna,
        "Generator": Generator,
        "deconstruct_post_async": deconstruct_post_async,
        "load_system_prompt": load_system_prompt,
        "load_repair_prompt": load_repair_prompt,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 输出与错误
# ═══════════════════════════════════════════════════════════════════════════════


def emit(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def fail(message: str, code: int = 1, **extra: Any) -> None:
    emit({"ok": False, "error": message, **extra})
    raise SystemExit(code)


def validation_dict(result: Any) -> dict:
    return {
        "passed": bool(result),
        "errors": list(result.errors),
        "warnings": list(result.warnings),
    }


def alignment_list(dna: Any) -> list[dict]:
    return [
        {"sentence_id": sid, "passed": ok, "detail": detail}
        for sid, ok, detail in dna.verify_all_alignments()
    ]


def require_valid(dna: Any, validate_dna: Any, what: str = "DNA") -> tuple[Any, list[dict]]:
    """结构校验 + 逐句对齐校验，任一失败即退出。"""
    result = validate_dna(dna)
    align = alignment_list(dna)
    if align and not all(item["passed"] for item in align):
        for item in align:
            if not item["passed"]:
                result.add_error(f"{item['sentence_id']} 逐词对齐失败：{item['detail']}")
    if not result:
        fail(
            f"{what} 校验未通过，拒绝写入/使用",
            errors=result.errors,
            warnings=result.warnings,
            alignment=align,
        )
    return result, align


# ═══════════════════════════════════════════════════════════════════════════════
# DNA 加载
# ═══════════════════════════════════════════════════════════════════════════════


def load_dna(target: str) -> Any:
    mods = dna_modules()
    PostDNA = mods["PostDNA"]
    library = mods["DNA_LIBRARY"]

    path = Path(target).expanduser()
    if path.is_file():
        try:
            return PostDNA.from_yaml(path)
        except Exception as exc:  # noqa: BLE001
            fail(f"读取 YAML 失败: {path}: {exc}", code=2)

    if not library.exists():
        fail(f"DNA 库不存在: {library}", code=2)

    for candidate in sorted(library.glob("*.yaml")):
        try:
            dna = PostDNA.from_yaml(candidate)
        except Exception:  # noqa: BLE001 - 跳过坏文件，继续找
            continue
        if dna.dna_id == target or candidate.stem == target:
            return dna

    available = sorted(p.stem for p in library.glob("*.yaml"))
    fail(
        f"找不到 DNA: {target}",
        code=2,
        available=available,
    )





# ═══════════════════════════════════════════════════════════════════════════════
# 命令：paths / library / show / report
# ═══════════════════════════════════════════════════════════════════════════════


def cmd_paths(args: argparse.Namespace) -> int:
    mods = dna_modules()
    # 触发项目 .env 加载（与 deconstruct 使用同一套环境）
    try:
        import agent_source.llm_client  # noqa: F401,WPS433
    except Exception:  # noqa: BLE001
        pass
    emit(
        {
            "ok": True,
            "repo_root": str(repo_root()),
            "dna_library": str(mods["DNA_LIBRARY"]),
            "prompts_dir": str(mods["PROMPTS_DIR"]),
            "python": sys.executable,
            "api_key_configured": bool(os.getenv("CCS_CODING_API_KEY")),
        }
    )
    return 0


def cmd_library(args: argparse.Namespace) -> int:
    mods = dna_modules()
    PostDNA = mods["PostDNA"]
    validate_dna = mods["validate_dna"]
    library = mods["DNA_LIBRARY"]

    items: list[dict] = []
    if library.exists():
        for path in sorted(library.glob("*.yaml")):
            try:
                dna = PostDNA.from_yaml(path)
            except Exception as exc:  # noqa: BLE001
                items.append({"file": path.name, "id": path.stem, "valid": False, "error": str(exc)})
                continue
            result = validate_dna(dna)
            items.append(
                {
                    "id": dna.dna_id,
                    "file": path.name,
                    "topic": dna.topic,
                    "sentences": len(dna.sentences),
                    "slots": sum(len(s.slots) for s in dna.sentences),
                    "valid": bool(result),
                    "errors": result.errors[:5],
                }
            )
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

    validate_dna = dna_modules()["validate_dna"]
    result = validate_dna(dna)
    align = alignment_list(dna)
    payload = {
        "ok": bool(result) and all(item["passed"] for item in align),
        "dna_id": dna.dna_id,
        "topic": dna.topic,
        "sentences": len(dna.sentences),
        "validation": validation_dict(result),
        "alignment": align,
        "alignment_all_passed": all(item["passed"] for item in align),
        "dna": dna.to_dict(),
    }
    if not args.no_yaml:
        payload["yaml"] = dna.to_yaml()
    emit(payload)
    return 0 if payload["ok"] else 1


def cmd_report(args: argparse.Namespace) -> int:
    dna = load_dna(args.dna)
    if args.json:
        emit(
            {
                "ok": all(item["passed"] for item in alignment_list(dna)),
                "dna_id": dna.dna_id,
                "report": dna.alignment_report(),
                "alignment": alignment_list(dna),
            }
        )
    else:
        print(dna.alignment_report())
    return 0


# ═══════════════════════════════════════════════════════════════════════════════
# 命令：validate / generate
# ═══════════════════════════════════════════════════════════════════════════════


def cmd_validate(args: argparse.Namespace) -> int:
    mods = dna_modules()
    dna = load_dna(args.dna)
    result = mods["validate_dna"](dna)
    align = alignment_list(dna)

    sample: dict | None = None
    try:
        generator = mods["Generator"](dna, random_seed=args.seed)
        generated = generator.generate_one()
        sample = {
            "text": generated.text,
            "validation": validation_dict(generated.validation),
            "overrides_used": generated.overrides_used,
        }
    except Exception as exc:  # noqa: BLE001
        sample = {"error": str(exc)}

    align_ok = all(item["passed"] for item in align)
    sample_ok = bool(sample.get("validation", {}).get("passed")) if "validation" in sample else False
    ok = bool(result) and align_ok and sample_ok
    emit(
        {
            "ok": ok,
            "dna_id": dna.dna_id,
            "dna_validation": validation_dict(result),
            "alignment_all_passed": align_ok,
            "alignment": align,
            "sample": sample,
        }
    )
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
    mods = dna_modules()
    dna = load_dna(args.dna)
    if not 1 <= args.count <= 200:
        fail("--count 必须在 1..200 之间", code=2)
    try:
        overrides = parse_overrides(args.overrides)
    except Exception as exc:  # noqa: BLE001
        fail(f"--overrides 解析失败: {exc}", code=2)

    generator = mods["Generator"](dna, random_seed=args.seed)
    results = generator.generate_many(count=args.count, base_overrides=overrides, validate=True)

    variants = []
    for item in results:
        passed = bool(item.validation) if item.validation else False
        if args.only_passed and not passed:
            continue
        row = {
            "index": item.index,
            "text": item.text,
            "passed": passed,
            "errors": item.validation.errors if item.validation else [],
            "warnings": item.validation.warnings if item.validation else [],
        }
        if args.include_overrides:
            row["overrides_used"] = item.overrides_used
        variants.append(row)

    passed_count = sum(1 for item in results if item.validation and bool(item.validation))
    ok = len(variants) > 0 and all(row["passed"] for row in variants)
    payload = {
        "ok": ok,
        "dna_id": dna.dna_id,
        "requested": args.count,
        "returned": len(variants),
        "passed": passed_count,
        "all_passed": passed_count == len(results),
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
# 命令：deconstruct / save / prompt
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


def write_yaml(dna: Any, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    dna.to_yaml(destination)
    return destination


def cmd_deconstruct(args: argparse.Namespace) -> int:
    mods = dna_modules()
    text = read_post_text(args).strip()
    if not text:
        fail("帖子文本为空", code=2)

    # 触发 .env 加载后再判断 key（llm_client 导入时加载）
    try:
        import agent_source.llm_client  # noqa: F401,WPS433
    except Exception as exc:  # noqa: BLE001
        fail(f"LLM 客户端不可用: {exc}", code=2)

    key_configured = bool(os.getenv("CCS_CODING_API_KEY"))
    if not key_configured:
        fail(
            "缺少 CCS_CODING_API_KEY，无法调用拆解 LLM。"
            "可在仓库 .env 配置，或让 agent 按 `dna.py prompt` 自行产出 JSON，再用 `dna.py save` 校验落库。",
            code=2,
            hint="不需要自动拆解时，使用 prompt + save 工作流",
        )
    try:
        dna, result = asyncio.run(mods["deconstruct_post_async"](text))
    except KeyboardInterrupt:
        fail("已中断", code=130)
    except Exception as exc:  # noqa: BLE001
        fail(f"拆解异常: {exc}", code=1)

    if dna is None:
        fail(
            "拆解失败：未得到可用 DNA",
            errors=result.errors,
            warnings=result.warnings,
        )

    align = alignment_list(dna)
    align_ok = all(item["passed"] for item in align)
    valid = bool(result) and align_ok

    payload: dict[str, Any] = {
        "ok": valid,
        "dna_id": dna.dna_id,
        "topic": dna.topic,
        "validation": validation_dict(result),
        "alignment_all_passed": align_ok,
        "alignment": align,
    }

    saved: str | None = None
    if args.save:
        if not valid:
            payload["saved"] = None
            payload["save_error"] = "校验未通过，未写入 dna_library"
        elif args.out:
            saved = str(write_yaml(dna, Path(args.out).expanduser()))
            payload["saved"] = saved
        else:
            library = mods["DNA_LIBRARY"]
            saved = str(write_yaml(dna, library / f"{dna.dna_id}.yaml"))
            payload["saved"] = saved
    elif args.out:
        saved = str(write_yaml(dna, Path(args.out).expanduser()))
        payload["out"] = saved

    if not args.no_yaml:
        payload["yaml"] = dna.to_yaml()

    emit(payload)
    return 0 if valid else 1


def parse_dna_input(raw: str, suffix: str) -> Any:
    mods = dna_modules()
    PostDNA = mods["PostDNA"]
    if suffix.lower() in {".yaml", ".yml"}:
        import yaml

        data = yaml.safe_load(raw)
    else:
        data = json.loads(raw)
    if isinstance(data, dict) and isinstance(data.get("dna"), dict):
        data = data["dna"]
    if not isinstance(data, dict):
        raise ValueError("输入必须是 PostDNA 对象，或含 dna 字段的包装对象")
    return PostDNA.from_dict(data)


def cmd_save(args: argparse.Namespace) -> int:
    mods = dna_modules()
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
        dna = parse_dna_input(raw, suffix)
    except Exception as exc:  # noqa: BLE001
        fail(f"解析 DNA 失败: {exc}", code=2)

    if not dna.dna_id:
        fail("dna_id 不能为空", code=2)
    import re

    if not re.match(DNA_ID_RE, dna.dna_id):
        fail(f"dna_id 非法（只允许字母/数字/下划线/短横线）: {dna.dna_id}", code=2)

    result, align = require_valid(dna, mods["validate_dna"])

    yaml_source = dna.to_yaml()
    if args.dry_run:
        emit(
            {
                "ok": True,
                "dry_run": True,
                "dna_id": dna.dna_id,
                "validation": validation_dict(result),
                "alignment_all_passed": all(item["passed"] for item in align),
                "yaml": yaml_source,
            }
        )
        return 0

    if args.out:
        destination = Path(args.out).expanduser()
    else:
        destination = mods["DNA_LIBRARY"] / f"{dna.dna_id}.yaml"
    existed = destination.exists()
    write_yaml(dna, destination)
    emit(
        {
            "ok": True,
            "dna_id": dna.dna_id,
            "file": str(destination),
            "overwrote": existed,
            "validation": validation_dict(result),
            "alignment_all_passed": all(item["passed"] for item in align),
        }
    )
    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    mods = dna_modules()
    system_prompt = mods["load_system_prompt"]()
    repair_prompt = mods["load_repair_prompt"]()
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
    parser.add_argument("--root", help="agent-source 仓库根目录（默认自动探测）")
    parser.add_argument("--debug", action="store_true", help="异常时输出完整 traceback")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("paths", help="显示仓库路径和 API key 状态")
    p.set_defaults(func=cmd_paths)

    p = sub.add_parser("library", help="列出 DNA 库")
    p.set_defaults(func=cmd_library)

    p = sub.add_parser("show", help="查看单个 DNA（JSON）")
    p.add_argument("dna", help="dna_id 或 YAML 文件路径")
    p.add_argument("--yaml", action="store_true", help="只输出 YAML 源码")
    p.add_argument("--report", action="store_true", help="只输出对齐报告")
    p.add_argument("--no-yaml", action="store_true", help="JSON 中省略 YAML 源码")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("report", help="输出 raw ↔ template ↔ align 对齐报告")
    p.add_argument("dna", help="dna_id 或 YAML 文件路径")
    p.add_argument("--json", action="store_true", help="JSON 输出")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("validate", help="校验 DNA 结构 + 对齐 + 生成样本")
    p.add_argument("dna", help="dna_id 或 YAML 文件路径")
    p.add_argument("--seed", type=int, default=None)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("generate", help="批量生成变体")
    p.add_argument("dna", help="dna_id 或 YAML 文件路径")
    p.add_argument("-n", "--count", type=int, default=10)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--overrides", help="JSON 字符串或 @file，如 '{\"S02\":{\"REL_01\":\"邻居\"}}'")
    p.add_argument("--only-passed", action="store_true", help="只返回通过四道防线的变体")
    p.add_argument("--include-overrides", action="store_true", help="输出每条变体的槽位取值")
    p.add_argument("--out", help="把结果 JSON 写入文件")
    p.set_defaults(func=cmd_generate)

    p = sub.add_parser("deconstruct", help="LLM 拆解帖子为 DNA（含修复轮）")
    p.add_argument("text", nargs="?", help="帖子原文；'-' 表示 stdin")
    p.add_argument("--file", help="从文件读取帖子原文")
    p.add_argument("--save", action="store_true", help="校验通过后写入 dna_library")
    p.add_argument("--out", help="另存 YAML 到指定路径（与 --save 同用时作为库外目标）")
    p.add_argument("--no-yaml", action="store_true", help="JSON 中省略 YAML 源码")
    p.set_defaults(func=cmd_deconstruct)

    p = sub.add_parser("save", help="校验并保存 DNA JSON/YAML 到 dna_library")
    p.add_argument("input", nargs="?", help="JSON/YAML 文件；缺省读 stdin")
    p.add_argument("--out", help="写到指定路径而不是 dna_library")
    p.add_argument("--dry-run", action="store_true", help="只校验并输出 YAML，不落盘")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("prompt", help="输出拆解 prompt（供 agent 自行拆解）")
    p.add_argument("--repair", action="store_true", help="输出修复 prompt")
    p.add_argument("--json", action="store_true", help="同时输出 system + repair")
    p.set_defaults(func=cmd_prompt)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    global _REPO_ROOT
    root = find_repo_root(args.root)
    if root is None:
        fail(
            "找不到 agent_source/post_dna 所在仓库。"
            "请设置环境变量 POST_DNA_ROOT=/path/to/agent-source，或使用 --root 指定。",
            code=2,
        )
    _REPO_ROOT = root
    sys.path.insert(0, str(root))
    try:
        return args.func(args)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        if args.debug:
            raise
        fail(f"{type(exc).__name__}: {exc}", code=1)


if __name__ == "__main__":
    sys.exit(main())