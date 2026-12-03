"""
post_dna.deconstructor — LLM 辅助帖拆解器

流程：
  1. 从 config/prompts/post_dna_deconstructor.md 加载 prompt（不硬编码）
  2. 把爆款帖原文发给 LLM
  3. LLM 返回结构化 DNA JSON
  4. 补全 dna_id、计算对齐校验
  5. 结构校验（缺配置直接报错，不兜底）

原则：prompt 在配置文件里，LLM 输出决定 DNA 内容，代码只做校验与装配。
"""

from __future__ import annotations

import json
import os
import re
import asyncio
from dataclasses import dataclass, field
from typing import Optional

from post_dna.paths import POST_DNA_DECONSTRUCTOR_PROMPT, POST_DNA_REPAIR_PROMPT
from post_dna.models import PostDNA
from post_dna.validator import Validator, ValidationResult


# 修复轮数上限（可配，默认 2 轮）
MAX_REPAIR_ROUNDS = int(os.getenv("AGENT_SOURCE_DECONSTRUCT_REPAIRS", "3"))


def _load_config_text(path, what: str) -> str:
    """从配置加载文本。文件缺失直接报错，不兜底。"""
    if not path.exists():
        raise FileNotFoundError(f"缺少{what}配置: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{what}配置为空: {path}")
    return text


def load_system_prompt() -> str:
    return _load_config_text(POST_DNA_DECONSTRUCTOR_PROMPT, "拆解 prompt")


def load_repair_prompt() -> str:
    return _load_config_text(POST_DNA_REPAIR_PROMPT, "修复 prompt")


def _slugify(text: str) -> str:
    """从中文标题生成英文 slug；无可用字符则用哈希。"""
    import hashlib
    ascii_words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    if ascii_words:
        return "-".join(ascii_words[:4])[:48]
    return "dna-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


@dataclass
class Deconstructor:
    validator: Validator = field(default_factory=Validator)

    async def deconstruct_async(
        self,
        post_text: str,
        llm_chat_func=None,
    ) -> tuple[Optional[PostDNA], ValidationResult]:
        """
        LLM 辅助拆解 → 程序化验证

        Args:
            post_text: 原始帖子文本
            llm_chat_func: async (system_prompt, user_message) -> str
        """
        if llm_chat_func is None:
            from post_dna.llm_client import llm_chat as _llm
            llm_chat_func = _llm

        # 1. 加载 prompt（配置文件）
        try:
            system_prompt = load_system_prompt()
        except Exception as e:
            return None, ValidationResult(passed=False, errors=[f"prompt 配置加载失败: {e}"])

        # 2. 调用 LLM
        try:
            raw = await llm_chat_func(
                system_prompt=system_prompt,
                user_message=f"拆解以下帖子：\n\n{post_text}",
                temperature=0.1,
                max_tokens=8000,
            )
        except Exception as e:
            return None, ValidationResult(passed=False, errors=[f"LLM 调用失败: {e}"])

        # 3. 解析 JSON（容忍代码块围栏）
        text = raw.strip()
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        def _parse(t: str):
            try:
                data = json.loads(t)
            except json.JSONDecodeError as e:
                return None, ValidationResult(passed=False, errors=[f"JSON 解析失败: {e}"])
            try:
                d = PostDNA.from_dict(data)
                d.original_text = post_text
            except Exception as e:
                return None, ValidationResult(passed=False, errors=[f"PostDNA 构造失败: {e}"])
            if not d.dna_id:
                d.dna_id = _slugify(d.topic or post_text[:24])
            v = self.validator.validate_dna(d)
            for sid, ok, detail in d.verify_all_alignments():
                if not ok:
                    v.add_error(f"{sid} 逐词对齐失败：{detail}")
            return d, v

        dna, validation = _parse(text)

        # 4. 校验失败 → 把错误回喂给 LLM 修复（最多 MAX_REPAIR_ROUNDS 轮）
        repair_template = None
        round_idx = 0
        while (dna is None or not validation) and round_idx < MAX_REPAIR_ROUNDS:
            round_idx += 1
            if repair_template is None:
                repair_template = load_repair_prompt()
            errs = "\n".join(f"- {e}" for e in validation.errors) or "- 未知错误"
            repair_msg = (repair_template
                          .replace("{{ERRORS}}", errs)
                          .replace("{{JSON}}", text[:12000]))
            try:
                raw2 = await llm_chat_func(
                    system_prompt=system_prompt,
                    user_message=repair_msg,
                    temperature=0.0,
                    max_tokens=8000,
                )
            except Exception as e:
                validation.add_error(f"第 {round_idx} 轮修复调用失败: {e}")
                break
            text2 = raw2.strip()
            if "```" in text2:
                text2 = text2.split("```")[1]
                if text2.startswith("json"):
                    text2 = text2[4:]
                text2 = text2.strip()
            dna2, v2 = _parse(text2)
            if dna2 is not None:
                dna, validation, text = dna2, v2, text2
            else:
                validation = v2
        return dna, validation

    def deconstruct(
        self,
        post_text: str,
    ) -> tuple[Optional[PostDNA], ValidationResult]:
        """同步包装（仅供脚本使用；在已有事件循环中请用 deconstruct_async）"""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.deconstruct_async(post_text))
        raise RuntimeError(
            "deconstruct() 不能在运行中的事件循环里调用，请改用 await deconstruct_async()"
        )


def deconstruct_post(post_text: str) -> tuple[Optional[PostDNA], ValidationResult]:
    """同步快捷函数：拆解一条帖子（供脚本/CLI 使用）"""
    return Deconstructor().deconstruct(post_text)


async def deconstruct_post_async(
    post_text: str,
) -> tuple[Optional[PostDNA], ValidationResult]:
    """异步快捷函数：供 FastAPI 等异步环境使用"""
    return await Deconstructor().deconstruct_async(post_text)