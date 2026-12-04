"""
post_dna_routes.py — Post DNA Lab API 路由

端点：
  POST /api/post_dna/deconstruct     — 拆解帖子为 DNA
  GET  /api/post_dna/library         — 列出 DNA 模板
  GET  /api/post_dna/library/{id}    — 获取单个 DNA
  POST /api/post_dna/generate        — 批量生成变体
  POST /api/post_dna/validate        — 校验 DNA
  GET  /api/post_dna/report/{id}     — 对齐报告
"""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from post_dna.paths import DNA_LIBRARY
from post_dna.models import PostDNA
from post_dna.generator import generate_variants
from post_dna.validator import validate_dna, validate_post
from post_dna.deconstructor import (
    deconstruct_post_async,
    load_system_prompt,
    load_repair_prompt,
    MAX_REPAIR_ROUNDS,
)

router = APIRouter(prefix="/api/post_dna", tags=["post_dna"])


# ── 请求/响应模型 ──

class DeconstructRequest(BaseModel):
    text: str

class GenerateRequest(BaseModel):
    dna_id: str
    count: int = 10
    overrides: dict[str, dict[str, str]] | None = None


# ── 端点 ──

@router.post("/deconstruct")
async def api_deconstruct(req: DeconstructRequest):
    """拆解帖子 → DNA JSON（含逐词对齐结果，可直接渲染）"""
    dna, validation = await deconstruct_post_async(req.text)
    if dna is None:
        raise HTTPException(status_code=422, detail=validation.summary())
    align_results = [
        {"sentence_id": sid, "passed": ok, "detail": detail}
        for sid, ok, detail in dna.verify_all_alignments()
    ]
    return {
        "ok": True,
        "dna": dna.to_dict(),
        "yaml_source": dna.to_yaml(),
        "validation": {
            "passed": bool(validation),
            "errors": validation.errors,
            "warnings": validation.warnings,
        },
        "alignment_results": align_results,
        "alignment_all_passed": all(r["passed"] for r in align_results),
    }


@router.post("/save")
async def api_save_dna(request: Request):
    """把人审后的 DNA 保存进 dna_library（幂等覆盖同名文件）"""
    body = await request.json()
    dna_dict = body.get("dna")
    if not dna_dict:
        raise HTTPException(status_code=400, detail="缺少 dna 字段")
    dna = PostDNA.from_dict(dna_dict)
    if not dna.dna_id:
        raise HTTPException(status_code=400, detail="dna_id 不能为空")
    from post_dna.validator import validate_dna as _validate_dna
    vr = _validate_dna(dna)
    if not vr:
        raise HTTPException(status_code=422, detail="DNA 校验未通过: " + "; ".join(vr.errors))
    DNA_LIBRARY.mkdir(parents=True, exist_ok=True)
    path = DNA_LIBRARY / f"{dna.dna_id}.yaml"
    dna.to_yaml(path)
    return {"ok": True, "file": path.name, "yaml_source": path.read_text(encoding="utf-8")}


@router.get("/deconstructor-config")
async def api_deconstructor_config():
    """返回拆解器配置：prompt + 模型信息"""
    import os
    return {
        "model": os.getenv("AGENT_SOURCE_MODEL", "qwen3.7-plus"),
        "endpoint": "https://coding.dashscope.aliyuncs.com/apps/anthropic/v1/messages",
        "system_prompt": load_system_prompt(),
        "repair_prompt": load_repair_prompt(),
        "max_repair_rounds": MAX_REPAIR_ROUNDS,
    }


@router.get("/library")
async def api_library():
    """列出所有已保存的 DNA 模板"""
    if not DNA_LIBRARY.exists():
        return {"templates": []}
    items = []
    for f in sorted(DNA_LIBRARY.glob("*.yaml")):
        try:
            dna = PostDNA.from_yaml(f)
            items.append({
                "id": dna.dna_id,
                "topic": dna.topic,
                "sentence_count": len(dna.sentences),
                "file": f.name,
            })
        except Exception as e:
            items.append({"id": f.stem, "error": str(e), "file": f.name})
    return {"templates": items}


@router.get("/library/{dna_id}")
async def api_get_dna(dna_id: str):
    """获取单个 DNA 完整数据（含对齐信息 + YAML 源码）"""
    for f in DNA_LIBRARY.glob("*.yaml"):
        try:
            dna = PostDNA.from_yaml(f)
            if dna.dna_id == dna_id or f.stem == dna_id:
                align_results = [
                    {"sentence_id": sid, "passed": ok, "detail": detail}
                    for sid, ok, detail in dna.verify_all_alignments()
                ]
                yaml_source = f.read_text(encoding="utf-8")
                return {
                    "dna": dna.to_dict(),
                    "yaml_source": yaml_source,
                    "yaml_file": f.name,
                    "alignment_report": dna.alignment_report(),
                    "alignment_results": align_results,
                    "alignment_all_passed": all(r["passed"] for r in align_results),
                }
        except Exception:
            continue
    raise HTTPException(status_code=404, detail=f"DNA '{dna_id}' not found")


@router.post("/generate")
async def api_generate(req: GenerateRequest):
    """批量生成变体"""
    dna = _load_dna(req.dna_id)
    results = generate_variants(
        dna,
        count=min(req.count, 50),
        overrides=req.overrides,
        validate=True,
    )
    return {
        "dna_id": dna.dna_id,
        "count": len(results),
        "passed": sum(1 for r in results if (r.validation.passed if r.validation is not None else False)),
        "variants": [
            {
                "index": r.index,
                "text": r.text,
                "errors": r.validation.errors if r.validation is not None else [],
                "warnings": r.validation.warnings if r.validation is not None else [],
                "passed": r.validation.passed if r.validation is not None else False,
            }
            for r in results
        ],
    }


@router.post("/validate")
async def api_validate(request: Request):
    """校验 DNA 结构 + 生成一条并校验"""
    body = await request.json()
    dna_id = body.get("dna_id", "")
    dna = _load_dna(dna_id)
    vr = validate_dna(dna)

    # 额外：生成一条做完整性校验
    sample = generate_variants(dna, count=1, validate=True)
    post_vr = sample[0].validation if sample else None

    return {
        "dna_validation": {
            "passed": bool(vr),
            "errors": vr.errors,
            "warnings": vr.warnings,
        },
        "post_validation": {
            "passed": post_vr.passed if post_vr else False,
            "errors": post_vr.errors if post_vr else [],
            "warnings": post_vr.warnings if post_vr else [],
            "sample_text": sample[0].text if sample else "",
        },
    }


@router.get("/report/{dna_id}")
async def api_report(dna_id: str):
    """获取完整对齐报告（raw ↔ code ↔ align）"""
    dna = _load_dna(dna_id)
    return {
        "report": dna.alignment_report(),
        "results": [
            {"sentence_id": sid, "passed": ok, "detail": detail}
            for sid, ok, detail in dna.verify_all_alignments()
        ],
    }


def _load_dna(dna_id: str) -> PostDNA:
    for f in DNA_LIBRARY.glob("*.yaml"):
        try:
            dna = PostDNA.from_yaml(f)
            if dna.dna_id == dna_id or f.stem == dna_id:
                return dna
        except Exception:
            continue
    raise HTTPException(status_code=404, detail=f"DNA '{dna_id}' not found")