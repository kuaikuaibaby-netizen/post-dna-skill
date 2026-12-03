"""
post_dna — 爆款帖子 DNA 拆解与程序化复刻系统

核心理念：
  不是让 LLM "模仿一条帖子"，而是用代码把爆款帖拆成精确的结构化模板，
  再用程序填充变量、执行跨句约束、生成结构完全一致但内容不同的新帖。

流程：
  1. Deconstructor: 输入爆款帖 → LLM 提取 → 输出 PostDNA（JSON/YAML）
  2. Human Review: 人审 DNA 模板、调整变量池、确认约束
  3. Generator: PostDNA + 新变量赋值 → 批量生成 10-100 条新帖
  4. Validator: 每条新帖通过硬校验（视角/完整度/降级防线/节奏）

本包独立于 agent-source，可单独安装使用。
"""

from post_dna.models import (
    PostDNA,
    ViralDriver,
    FuelFactor,
    NarrativeGuardrail,
    SentenceSlot,
    SlotValue,
    CorefEdge,
    ProgressionEdge,
    EchoEdge,
    RelationGraph,
    GeneratedPost,
    ThemeBundle,
)
from post_dna.generator import Generator, generate_variants
from post_dna.validator import (
    Validator,
    ValidationResult,
    validate_post,
)
from post_dna.deconstructor import (
    Deconstructor,
    deconstruct_post,
)

__all__ = [
    "PostDNA", "ViralDriver", "FuelFactor", "NarrativeGuardrail",
    "SentenceSlot", "SlotValue", "CorefEdge", "ProgressionEdge",
    "EchoEdge", "RelationGraph", "GeneratedPost", "ThemeBundle",
    "Generator", "generate_variants",
    "Validator", "ValidationResult", "validate_post",
    "Deconstructor", "deconstruct_post",
]