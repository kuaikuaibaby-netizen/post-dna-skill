"""
post_dna — 爆款帖通用叙事 IR 拆解与跨题材改编引擎

四层 IR：
  节拍表 BeatEntry        — 每一拍的信息差
  实体卡 EntityCard       — 谁是谁、轨道绑定、出场锚点
  状态图 EntityStateTransition — 因果与关系变化
  文风指纹 StyleFingerprint — 可量化、可复刻的表面特征

改编侧：
  AdaptationBlueprint + 原子功能粒子图 — 逐 ID 等价编译，缺一粒子即判失败

四步隔离流程见 docs/IR_PIPELINE_SOP.md。

本包独立于 agent-source，可单独安装使用。
"""

from post_dna.models import (
    # Layer 1~4
    BeatEntry,
    EntityCard,
    EntityStateTransition,
    StyleFingerprint,
    NarrativeIR,
    # 玩家图
    Particle,
    ParticleRelation,
    # 改编侧
    AdaptedBeat,
    AdaptedStateTransition,
    MappedParticle,
    MappedRelation,
    AdaptationBlueprint,
)
from post_dna.validator import (
    ValidationResult,
    IRValidator,
    validate_ir,
    validate_adapted_post,
)

__all__ = [
    "BeatEntry", "EntityCard", "EntityStateTransition", "StyleFingerprint",
    "NarrativeIR", "Particle", "ParticleRelation",
    "AdaptedBeat", "AdaptedStateTransition", "MappedParticle", "MappedRelation",
    "AdaptationBlueprint",
    "ValidationResult", "IRValidator", "validate_ir", "validate_adapted_post",
]