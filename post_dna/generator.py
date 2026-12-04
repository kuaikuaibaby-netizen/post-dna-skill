"""
post_dna.generator — 帖子槽位填充生成器

职责：
  1. 输入 PostDNA + 一组变量覆盖 → 输出新帖文本
  2. 自动解决共指约束：同一实体的所有槽位同步替换
  3. 支持从备选池随机采样、按类型约束过滤
  4. 生成后通过 Validator 硬校验

用法:
    dna = PostDNA.from_yaml(Path("scarf_regret.yaml"))

    # 方案 A: 自动从备选池采样
    results = generate_variants(dna, count=10)

    # 方案 B: 手动指定关键变量覆盖
    results = generate_variants(dna, count=5, overrides={
        "S02": {"REL_01": "儿子的钢琴老师"},
        "S03": {"PROP_01": "浅灰色手套"},
    })
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from post_dna.models import (
    PostDNA,
    SentenceSlot,
    SlotValue,
    GeneratedPost,
    ThemeBundle,
)
from post_dna.validator import Validator, ValidationResult

_DEFAULT_VALIDATOR = Validator()


@dataclass
class Generator:
    dna: PostDNA
    validator: Validator = field(default_factory=lambda: _DEFAULT_VALIDATOR)
    random_seed: Optional[int] = None

    def __post_init__(self):
        if self.random_seed is not None:
            random.seed(self.random_seed)

    # ══════════════════════════════════════════
    # 公开 API
    # ══════════════════════════════════════════

    def generate_one(
        self,
        overrides: dict[str, dict[str, str]] | None = None,
    ) -> GeneratedPost:
        """
        生成一条新帖。

        覆盖优先级：
          1. 用户显式传入的 overrides
          2. 随机从备选池 alternatives 中抽取
          3. 使用 DNA 中的原始 value
        """
        overrides = overrides or {}
        resolved = self._resolve_overrides(overrides)
        text = self._render(resolved)
        validation = self.validator.validate_post(text, self.dna, resolved)

        return GeneratedPost(
            index=0,
            text=text,
            overrides_used=resolved,
            validation=validation,
        )

    def generate_many(
        self,
        count: int = 10,
        base_overrides: dict[str, dict[str, str]] | None = None,
        validate: bool = True,
    ) -> list[GeneratedPost]:
        """
        批量生成多条新帖。每条从备选池独立随机采样。

        注意事项：
          - 只有显式声明了 alternatives 的槽位会随机
          - DNA 原始值 = 兜底，不会随 runs 改变
          - 共指绑定边会被自动传播
        """
        results: list[GeneratedPost] = []
        base_overrides = base_overrides or {}

        for i in range(count):
            # 每条独立采样，但基覆盖不变
            sample = dict(base_overrides)  # 浅拷贝足够
            resolved = self._resolve_overrides(sample)
            text = self._render(resolved)
            validation = None
            if validate:
                validation = self.validator.validate_post(text, self.dna, resolved)
                if validation.errors:
                    # 降级重试：重新采样一次
                    for retry in range(3):
                        sample2 = dict(base_overrides)
                        resolved2 = self._resolve_overrides(sample2)
                        text2 = self._render(resolved2)
                        validation2 = self.validator.validate_post(text2, self.dna, resolved2)
                        if not validation2.errors:
                            resolved, text, validation = resolved2, text2, validation2
                            break

            results.append(GeneratedPost(
                index=i + 1,
                text=text,
                overrides_used=resolved,
                validation=validation,
            ))

        return results

    def generate_with_bundle(
        self,
        bundle: ThemeBundle | None = None,
        bundle_name: str | None = None,
    ) -> GeneratedPost:
        """用指定题材 bundle 生成一条变体，所有变量一起切，保持融洽。"""
        if bundle is None and bundle_name:
            bundle = self._find_bundle(bundle_name)
        if bundle is None:
            # 随机选一个 bundle
            bundles = self.dna.theme_bundles
            if bundles:
                bundle = random.choice(bundles)
            else:
                # 无 bundle，回退到普通生成
                return self.generate_one()

        # bundle 的 slots 是按 {S01: {SUBJ_01: "值", ...}} 组织的
        resolved = self._resolve_overrides(bundle.slots)
        text = self._render(resolved)
        validation = self.validator.validate_post(text, self.dna, resolved)

        return GeneratedPost(
            index=0,
            text=text,
            overrides_used=resolved,
            validation=validation,
        )

    def generate_many_with_bundles(
        self,
        count: int = 10,
        bundle_name: str | None = None,
    ) -> list[GeneratedPost]:
        """每个变体从一个 theme bundle 生成，所有变量一起切。"""
        bundles = self.dna.theme_bundles
        if not bundles:
            return self.generate_many(count=count, validate=True)

        results: list[GeneratedPost] = []
        for i in range(count):
            if bundle_name:
                b = self._find_bundle(bundle_name)
                if b is None:
                    continue
            else:
                b = random.choice(bundles)

            resolved = self._resolve_overrides(b.slots)
            text = self._render(resolved)
            validation = self.validator.validate_post(text, self.dna, resolved)

            # 失败的降级重试
            if validation is not None and validation.errors:
                for _ in range(3):
                    b2 = random.choice(bundles)
                    resolved2 = self._resolve_overrides(b2.slots)
                    text2 = self._render(resolved2)
                    v2 = self.validator.validate_post(text2, self.dna, resolved2)
                    if not v2.errors:
                        resolved, text, validation = resolved2, text2, v2
                        break

            results.append(GeneratedPost(
                index=i + 1,
                text=text,
                overrides_used=resolved,
                validation=validation,
            ))
        return results

    def _find_bundle(self, name: str) -> ThemeBundle | None:
        for b in self.dna.theme_bundles:
            if b.name == name:
                return b
        return None

    # ══════════════════════════════════════════
    # 内部
    # ══════════════════════════════════════════

    def _resolve_overrides(
        self, user_overrides: dict[str, dict[str, str]]
    ) -> dict[str, dict[str, str]]:
        """
        展开覆盖为完整槽位映射表：
          1. 从 user_overrides 开始
          2. 补全所有槽位（alternatives 随机采样 / 原始值兜底）
          3. 传播共指绑定（此时所有槽位都已填充完毕）
        """
        # 按 S03.PROP_01 路径 → 值 的展平视图
        flat: dict[str, str] = {}
        for sid, ovr in user_overrides.items():
            for code, val in ovr.items():
                flat[f"{sid}.{code}"] = val

        # 先补全未被覆盖的槽位（从 alternatives 随机选或兜底）
        for s in self.dna.sentences:
            for code, sv in s.slots.items():
                path = f"{s.id}.{code}"
                if path in flat:
                    continue
                if sv.alternatives:
                    flat[path] = random.choice(sv.alternatives)
                else:
                    flat[path] = sv.value

        # 再传播共指（此时所有槽位都已填充，可以正确检测修改）
        flat = self._propagate_coref(flat)

        # 回聚为 {S01: {SUBJ_01: ..., ...}, S02: {...}}
        result: dict[str, dict[str, str]] = {}
        for path, val in flat.items():
            sid, code = path.split(".", 1)
            result.setdefault(sid, {})[code] = val

        return result

    def _propagate_coref(self, flat: dict[str, str]) -> dict[str, str]:
        """
        共指传播：如果 flat 中修改了同一条共指边的任一槽位，
        则用该值同步到该边的所有其他槽位。

        短称派生优先级 (Issue #10)：
          1. 显式 short_form — 槽位声明了 short_form，直接用
          2. 全称 ≤3 汉字 → 短称同全称
          3. 兜底 — edge.short_form(full_value) 机械切尾
        """
        import re as _re2
        result = dict(flat)
        for edge in self.dna.relation_graph.coref_edges:
            modified_paths = [p for p in edge.slot_paths if p in result]
            if modified_paths:
                # 取第一个被修改的值作为整条边的统一值（全称）
                full_value = result[modified_paths[0]]
                for p in edge.slot_paths:
                    if edge.shorten_from and p != edge.shorten_from:
                        # 短称槽位
                        sv = self.dna.get_slot(p)
                        if sv:
                            # 优先级 1: 显式 short_form
                            if sv.short_form:
                                result[p] = sv.short_form
                            else:
                                # 优先级 2: 全称 ≤3 汉字 → 短称同全称
                                cn_chars = _re2.findall(r"[\u4e00-\u9fff]", full_value)
                                if len(cn_chars) <= 3:
                                    result[p] = full_value
                                else:
                                    # 优先级 3: 兜底机械切尾
                                    result[p] = edge.short_form(full_value)
                    else:
                        result[p] = full_value
        return result

    def _render(self, resolved: dict[str, dict[str, str]]) -> str:
        """用完整槽位映射渲染帖子文本"""
        return self.dna.render_with_overrides(resolved)


# ═══════════════════════════════════════════════════════════════════════════════
# 模块级快捷函数
# ═══════════════════════════════════════════════════════════════════════════════


def generate_variants(
    dna: PostDNA,
    count: int = 10,
    overrides: dict[str, dict[str, str]] | None = None,
    validate: bool = True,
) -> list[GeneratedPost]:
    """
    从 DNA 生成 count 条变体。

    Args:
        dna: 帖子 DNA
        count: 生成数量
        overrides: 显式覆盖某些槽位值，如 {"S02": {"REL_01": "儿子的钢琴老师"}}
        validate: 是否校验（建议始终开启）

    Returns:
        GeneratedPost 列表，每条包含 text + validation
    """
    gen = Generator(dna)
    return gen.generate_many(count=count, base_overrides=overrides, validate=validate)


def render_dna(dna: PostDNA) -> str:
    """渲染 DNA 为原始文本（所有槽位用 DNA 默认值填充）"""
    return dna.render()