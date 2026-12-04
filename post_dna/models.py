"""
post_dna.models — 通用叙事 IR 数据模型

四层：
  Layer 1: 节拍表 BeatEntry      — 每一拍的信息差（表层事实 / 隐含推导 / 落差）
  Layer 2: 实体卡 EntityCard     — 谁是谁、与主角的轨道绑定、出场锚点
  Layer 3: 状态图 EntityStateTransition — 因果与关系变化
  Layer 4: 文风指纹 StyleFingerprint    — 可量化、可复刻的表面特征

改编侧：
  AdaptationBlueprint + Particle 图 — 原子功能粒子逐 ID 等价编译

旧版 PostDNA（逐字抠槽 + 四道防线）已下线。
"""

from __future__ import annotations

import json
import yaml
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Optional

@dataclass
class BeatEntry:
    """单个叙事节拍：表层事实 + 隐含推导 + 信息落差"""
    id: str                              # B01, B02, ...
    exact_quote: str                     # 原文原句锚点（游标递增校验）
    surface_fact: str                    # 读者看到了什么（客观事实层）
    implied_derivation: str              # 读者脑补了什么（推导层）
    info_drop: str                       # 悬念/反转/情绪落差
    keep_implicit: bool = True           # 改编时此推导严禁说破
    role: str = ""                       # 节拍叙事功能
    emotional_function: str = ""         # 触发读者的情绪

    @classmethod
    def from_dict(cls, d: dict) -> "BeatEntry":
        return cls(
            id=d.get("id", ""),
            exact_quote=d.get("exact_quote", ""),
            surface_fact=d.get("surface_fact", ""),
            implied_derivation=d.get("implied_derivation", ""),
            info_drop=d.get("info_drop", ""),
            keep_implicit=d.get("keep_implicit", True),
            role=d.get("role", ""),
            emotional_function=d.get("emotional_function", ""),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "exact_quote": self.exact_quote,
            "surface_fact": self.surface_fact,
            "implied_derivation": self.implied_derivation,
            "info_drop": self.info_drop,
            "keep_implicit": self.keep_implicit,
            "role": self.role,
            "emotional_function": self.emotional_function,
        }


@dataclass
class EntityStateTransition:
    """实体状态转移：通用 (实体, 初始状态, 触发动作, 结果状态, 约束, 证据) 六元组"""
    entity: str                          # 实体名称
    from_state: str                      # 初始状态
    trigger_action: str                  # 触发动作
    to_state: str                        # 结果状态
    constraint: str                      # 为什么不可逆/有冲击力
    evidence_quotes: list[str] = field(default_factory=list)  # 锚点（≥1 条，跨句分布时多条）

    @classmethod
    def from_dict(cls, d: dict) -> "EntityStateTransition":
        return cls(
            entity=d.get("entity", ""),
            from_state=d.get("from_state", ""),
            trigger_action=d.get("trigger_action", ""),
            to_state=d.get("to_state", ""),
            constraint=d.get("constraint", ""),
            evidence_quotes=d.get("evidence_quotes", []),
        )

    def to_dict(self) -> dict:
        return {
            "entity": self.entity,
            "from_state": self.from_state,
            "trigger_action": self.trigger_action,
            "to_state": self.to_state,
            "constraint": self.constraint,
            "evidence_quotes": self.evidence_quotes,
        }


@dataclass
class StyleFingerprint:
    """文风指纹：可量化、可复刻的表面特征"""
    perspective: str = ""                # first_person | third_party_hearsay | direct_narration
    narrator_shield: str | None = None   # 转述外壳词
    avg_sentence_chars: float = 0.0      # ★ 程序从 original_text 自动计算
    sentence_lengths: list[int] = field(default_factory=list)  # ★ 程序自动计算
    punctuation_profile: str = ""        # ★ 程序自动计算
    register: str = ""                   # colloquial | formal | journal | hybrid
    opener_pattern: str = ""             # 抽象句式结构，严禁抄录原帖字句
    closer_pattern: str = ""             # 抽象句式结构

    @classmethod
    def from_dict(cls, d: dict) -> "StyleFingerprint":
        return cls(
            perspective=d.get("perspective", ""),
            narrator_shield=d.get("narrator_shield"),
            avg_sentence_chars=d.get("avg_sentence_chars", 0.0),
            sentence_lengths=d.get("sentence_lengths", []),
            punctuation_profile=d.get("punctuation_profile", ""),
            register=d.get("register", ""),
            opener_pattern=d.get("opener_pattern", ""),
            closer_pattern=d.get("closer_pattern", ""),
        )

    def to_dict(self) -> dict:
        return {
            "perspective": self.perspective,
            "narrator_shield": self.narrator_shield,
            "avg_sentence_chars": self.avg_sentence_chars,
            "sentence_lengths": self.sentence_lengths,
            "punctuation_profile": self.punctuation_profile,
            "register": self.register,
            "opener_pattern": self.opener_pattern,
            "closer_pattern": self.closer_pattern,
        }

    @staticmethod
    def _punctuation_thresholds() -> dict:
        """从 gate_rules.yaml 读取标点特征分类阈值。配置缺失直接报错。"""
        from post_dna.paths import CONFIG_DIR
        rules = yaml.safe_load((CONFIG_DIR / "gate_rules.yaml").read_text(encoding="utf-8"))
        th = rules.get("style_fingerprint", {}).get("punctuation")
        if not th:
            raise KeyError(
                "gate_rules.yaml 缺少 style_fingerprint.punctuation —— "
                "标点阈值必须外置，不在代码里写死"
            )
        return th

    @staticmethod
    def compute_from_text(text: str) -> dict:
        """从 original_text 自动计算可量化维度。拆解阶段不应手填这些字段。"""
        lines = [ln.strip() for ln in text.strip().split("\n") if ln.strip()]
        lengths = [len(ln) for ln in lines]
        avg = sum(lengths) / len(lengths) if lengths else 0.0

        # 标点特征（阈值从 gate_rules.yaml 的 style_fingerprint.punctuation 读取）
        th = StyleFingerprint._punctuation_thresholds()
        total = len(text)
        if total == 0:
            profile = "unknown"
        else:
            periods = text.count("。") + text.count(".")
            commas = text.count("，") + text.count(",") + text.count("、")
            semicolons = text.count("；") + text.count(";")
            if periods / max(total, 1) > th["period_heavy"]:
                profile = "period_heavy"
            elif semicolons / max(total, 1) > th["semicolon_chain"]:
                profile = "semicolon_chain"
            elif commas / max(total, 1) > th["comma_dense"]:
                profile = "comma_dense"
            else:
                profile = "mixed"

        return {
            "sentence_lengths": lengths,
            "avg_sentence_chars": round(avg, 1),
            "punctuation_profile": profile,
        }


@dataclass
class EntityCard:
    """角色定位卡：谁是谁、在新叙事里是否自解释。

    解决的问题：高语境称谓（男友/嫂子）自带关系坐标，换成低语境昵称
    （王哥/琳姐）后关系信息归零，读者不知道这人是谁、凭什么介入。
    intro_anchor 强制规定该角色首次出场时必须附带的身份交代短语。
    """
    name: str = ""                      # 称谓，如「嫂子」「王哥」
    structural_role: str = ""           # 抽象叙事位阶：镜像前辈 | 系统引入者 | 权威者 | 信物传递者
    relation_to_protagonist: str = ""   # ★ 制度/轨道绑定关系，不能只写泛称
    #   反例（不足）：「同事」「领导」「比我早几年入局」
    #   正例（充分）：「主角进入该系统后的未来镜像位——她的今天即我的明天」
    #                「掌握我录用决定权的人，我能否入局由他单方面决定」
    track_binding: str = ""             # ★ 绑定类型枚举：
    #   same_track          同一条不可逆轨道（她的今天=我的明天）
    #   power_subordinate   单向权力从属（他决定我能否入局）
    #   interest_symbiosis  利益共生（拆伙即双方受损）
    #   none                无制度性绑定（仅偶发交集）
    intro_anchor: str = ""              # 首次出场的身份锚定短语；称谓自身自解释时可留空
    # 例：'带了五年项目的老员工琳姐' —— 正文必须原样出现该短语

    TRACK_BINDINGS = ("same_track", "power_subordinate", "interest_symbiosis", "none")

    @classmethod
    def from_dict(cls, d: dict) -> "EntityCard":
        if not d:
            return cls()
        return cls(
            name=d.get("name", ""),
            structural_role=d.get("structural_role", ""),
            relation_to_protagonist=d.get("relation_to_protagonist", ""),
            track_binding=d.get("track_binding", ""),
            intro_anchor=d.get("intro_anchor", ""),
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "structural_role": self.structural_role,
            "relation_to_protagonist": self.relation_to_protagonist,
            "track_binding": self.track_binding,
            "intro_anchor": self.intro_anchor,
        }

    def is_empty(self) -> bool:
        return not any([self.name, self.structural_role,
                        self.relation_to_protagonist, self.track_binding,
                        self.intro_anchor])


@dataclass
class Particle:
    """原子功能粒子：一个在故事里不可替代的功能位。

    与「字面槽位」的区别：槽位拆的是词（车厘子/围裙/红包），
    粒子拆的是这个元素在故事里干的活（诚意证明 / 常态化压榨证据 / 契约凭证）。
    槽位导致换词洗稿；粒子允许物理世界全换，但功能与受力关系必须 1:1。
    """
    id: str = ""                  # P1, P2, ...
    surface_value: str = ""       # 原帖表层是什么（车厘子 / 嫂子 / 见面红包）
    functional_role: str = ""     # 叙事功能位（入局节点 / 诚意礼 / 镜像前辈 / 契约凭证 …）
    invariant_rule: str = ""      # 换题材时绝对不能破的硬约束
    exact_quote: str = ""         # 原文锚点

    @classmethod
    def from_dict(cls, d: dict) -> "Particle":
        if not d:
            return cls()
        return cls(
            id=d.get("id", ""),
            surface_value=d.get("surface_value", ""),
            functional_role=d.get("functional_role", ""),
            invariant_rule=d.get("invariant_rule", ""),
            exact_quote=d.get("exact_quote", ""),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "surface_value": self.surface_value,
            "functional_role": self.functional_role,
            "invariant_rule": self.invariant_rule,
            "exact_quote": self.exact_quote,
        }


@dataclass
class ParticleRelation:
    """粒子间受力边：谁对谁做了什么，为什么这条边不能断。"""
    source_id: str = ""           # 源粒子 ID，或 "protagonist" 代表主角本人
    target_id: str = ""
    relation_type: str = ""       # future_version_of | deprivation | contract_sever | comment_on
    necessity: str = ""           # 这条边为什么不能断

    RELATION_TYPES = ("future_version_of", "deprivation",
                      "contract_sever", "comment_on")

    @classmethod
    def from_dict(cls, d: dict) -> "ParticleRelation":
        if not d:
            return cls()
        return cls(
            source_id=d.get("source_id", ""),
            target_id=d.get("target_id", ""),
            relation_type=d.get("relation_type", ""),
            necessity=d.get("necessity", ""),
        )

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation_type": self.relation_type,
            "necessity": self.necessity,
        }


@dataclass
class GenreSlot:
    """体裁核心槽位：一条内容 + 一个原文逐字锚点。

    source_quote 是强制项：抽出任何要素都必须能指回原文。
    原文确实没有这个要素时，整个 slot 不出现，并在 NarrativeIR.null_slots 声明。
    """
    key: str = ""            # 槽位名，须在 genres.yaml 的 required/optional 里
    content: str = ""        # 抽出来的内容
    source_quote: str = ""   # 原文逐字摘录（校验时必须是 original_text 的子串）

    @classmethod
    def from_dict(cls, d: dict) -> "GenreSlot":
        if not d:
            return cls()
        return cls(
            key=d.get("key", ""),
            content=d.get("content", ""),
            source_quote=d.get("source_quote", ""),
        )

    def to_dict(self) -> dict:
        return {"key": self.key, "content": self.content, "source_quote": self.source_quote}


def load_genres() -> dict:
    """从 config/genres.yaml 加载体裁路由表。缺失直接报错，不兜底。"""
    from post_dna.paths import CONFIG_DIR
    path = CONFIG_DIR / "genres.yaml"
    if not path.exists():
        raise FileNotFoundError(f"缺少体裁路由配置: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not data or "genres" not in data:
        raise ValueError(f"genres.yaml 格式错误，缺少 genres: 节")
    return data["genres"]


@dataclass
class NarrativeIR:
    """一条帖子的完整通用中间表示 — 零 engine_type 分支"""
    ir_id: str = ""
    original_text: str = ""              # ★ 必须由程序从源文件注入，不允许手抄
    topic: str = ""
    engine_tag: str = ""                 # 仅参考标签，不参与校验分派
    beat_sheet: list[BeatEntry] = field(default_factory=list)
    state_graph: list[EntityStateTransition] = field(default_factory=list)
    style: StyleFingerprint = field(default_factory=StyleFingerprint)
    entities: list[EntityCard] = field(default_factory=list)  # ★ 角色定位表（向后兼容，旧夹具为空）
    surface_motifs: list[str] = field(default_factory=list)   # ★ 原帖表面母题：物理场景/道具/特征动作词
    genre: str = ""                                           # ★ 体裁（genres.yaml 的 key）
    genre_slots: list[GenreSlot] = field(default_factory=list)  # ★ 该体裁的核心槽位
    null_slots: list[str] = field(default_factory=list)       # ★ 显式声明「原帖确实没有」的槽位
    # null_slots 的意义：必填校验会逼模型编造不存在的要素。
    # 允许显式声明 null 之后，模型不必为了过校验而幻觉。
    particles: list[Particle] = field(default_factory=list)          # ★ 原子功能粒子表
    relations: list[ParticleRelation] = field(default_factory=list)  # ★ 粒子间受力边
    # 作用：n-gram 挡不住「同义词洗场景」——把厨房/围裙/汤/喝茶逐个换成近义词，
    # 3-gram 重合率会掉到 10% 以下，但物理世界原封不动搬过来了。
    # 跨题材改编必须彻底脱离这些母题。

    @classmethod
    def from_dict(cls, d: dict) -> "NarrativeIR":
        style = StyleFingerprint.from_dict(d.get("style", {}))
        # 自动计算可量化维度
        computed = StyleFingerprint.compute_from_text(d.get("original_text", ""))
        if computed["sentence_lengths"]:
            style.sentence_lengths = computed["sentence_lengths"]
        if computed["avg_sentence_chars"]:
            style.avg_sentence_chars = computed["avg_sentence_chars"]
        if computed["punctuation_profile"]:
            style.punctuation_profile = computed["punctuation_profile"]

        return cls(
            ir_id=d.get("ir_id", ""),
            original_text=d.get("original_text", ""),
            topic=d.get("topic", ""),
            engine_tag=d.get("engine_tag", ""),
            beat_sheet=[BeatEntry.from_dict(b) for b in d.get("beat_sheet", [])],
            state_graph=[EntityStateTransition.from_dict(s) for s in d.get("state_graph", [])],
            style=style,
            entities=[EntityCard.from_dict(e) for e in d.get("entities", [])],
            surface_motifs=d.get("surface_motifs", []),
            particles=[Particle.from_dict(x) for x in d.get("particles", [])],
            relations=[ParticleRelation.from_dict(x) for x in d.get("relations", [])],
            genre=d.get("genre", ""),
            genre_slots=[GenreSlot.from_dict(x) for x in d.get("genre_slots", [])],
            null_slots=d.get("null_slots", []),
        )

    @classmethod
    def from_json(cls, text: str) -> "NarrativeIR":
        return cls.from_dict(json.loads(text))

    def to_dict(self) -> dict:
        return {
            "ir_id": self.ir_id,
            "original_text": self.original_text,
            "topic": self.topic,
            "engine_tag": self.engine_tag,
            "beat_sheet": [b.to_dict() for b in self.beat_sheet],
            "state_graph": [s.to_dict() for s in self.state_graph],
            "style": self.style.to_dict(),
            "entities": [e.to_dict() for e in self.entities],
            "surface_motifs": self.surface_motifs,
            "particles": [x.to_dict() for x in self.particles],
            "relations": [x.to_dict() for x in self.relations],
            "genre": self.genre,
            "genre_slots": [x.to_dict() for x in self.genre_slots],
            "null_slots": self.null_slots,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

# ═══════════════════════════════════════════════════════════════════════════════
# 改编蓝图 — 阶段 B Step 2
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class AdaptedBeat:
    """源 IR 一个节拍到新题材的逐拍映射"""
    source_beat_id: str = ""
    new_surface_fact: str = ""
    new_implied_derivation: str = ""
    keep_implicit: bool = True
    feasibility_check: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "AdaptedBeat":
        return cls(
            source_beat_id=d.get("source_beat_id", ""),
            new_surface_fact=d.get("new_surface_fact", ""),
            new_implied_derivation=d.get("new_implied_derivation", ""),
            keep_implicit=d.get("keep_implicit", True),
            feasibility_check=d.get("feasibility_check", ""),
        )

    def to_dict(self) -> dict:
        return {
            "source_beat_id": self.source_beat_id,
            "new_surface_fact": self.new_surface_fact,
            "new_implied_derivation": self.new_implied_derivation,
            "keep_implicit": self.keep_implicit,
            "feasibility_check": self.feasibility_check,
        }


@dataclass
class AdaptedStateTransition:
    """源 IR 一个状态转移到新题材的实体映射"""
    new_entity: str = ""
    new_from_state: str = ""
    new_trigger_action: str = ""
    new_to_state: str = ""
    new_constraint: str = ""
    feasibility_check: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "AdaptedStateTransition":
        return cls(
            new_entity=d.get("new_entity", ""),
            new_from_state=d.get("new_from_state", ""),
            new_trigger_action=d.get("new_trigger_action", ""),
            new_to_state=d.get("new_to_state", ""),
            new_constraint=d.get("new_constraint", ""),
            feasibility_check=d.get("feasibility_check", ""),
        )

    def to_dict(self) -> dict:
        return {
            "new_entity": self.new_entity,
            "new_from_state": self.new_from_state,
            "new_trigger_action": self.new_trigger_action,
            "new_to_state": self.new_to_state,
            "new_constraint": self.new_constraint,
            "feasibility_check": self.feasibility_check,
        }


@dataclass
class MappedParticle:
    """源粒子在新题材中的编译结果：逐 ID 1:1 等价。"""
    source_id: str = ""           # 对应源 Particle.id
    new_surface_value: str = ""   # 新题材中的表层载体（人读描述）
    anchor_tokens: list[str] = field(default_factory=list)
    # ★ 落地锚点：成稿正文里必须出现的具体词/短语（1-3 个），
    # 用来确定性验证这颗粒子真的写进了正文，而不只是蓝图里声明了。
    # 例：P4 镜像前辈 → ["老周", "核心线"]
    invariant_check: str = ""     # 自证满足源粒子的 invariant_rule
    disposition: str = ""         # exact | equivalent | weaker（降级需注明原因）

    @classmethod
    def from_dict(cls, d: dict) -> "MappedParticle":
        if not d: return cls()
        return cls(source_id=d.get("source_id",""), new_surface_value=d.get("new_surface_value",""),
                   anchor_tokens=d.get("anchor_tokens", []),
                   invariant_check=d.get("invariant_check",""), disposition=d.get("disposition",""))

    def to_dict(self) -> dict:
        return {"source_id":self.source_id, "new_surface_value":self.new_surface_value,
                "anchor_tokens":self.anchor_tokens,
                "invariant_check":self.invariant_check, "disposition":self.disposition}


@dataclass
class MappedRelation:
    """源关系边在新题材中的覆盖声明。"""
    source_id: str = ""
    target_id: str = ""
    mapped: bool = True           # 是否覆盖
    downgrade: bool = False       # 是否降级

    @classmethod
    def from_dict(cls, d: dict) -> "MappedRelation":
        if not d: return cls()
        return cls(source_id=d.get("source_id",""), target_id=d.get("target_id",""),
                   mapped=d.get("mapped",True), downgrade=d.get("downgrade",False))

    def to_dict(self) -> dict:
        return {"source_id":self.source_id, "target_id":self.target_id,
                "mapped":self.mapped, "downgrade":self.downgrade}


@dataclass
class AdaptationBlueprint:
    """从源 NarrativeIR 到新题材的逻辑蓝图 — 此步严禁写正文"""
    blueprint_id: str = ""
    source_ir_id: str = ""
    new_topic: str = ""
    new_engine_tag: str = ""
    beat_mappings: list = field(default_factory=list)
    state_mappings: list = field(default_factory=list)
    style_inheritance: str = ""
    entities: list[EntityCard] = field(default_factory=list)  # ★ 新题材角色定位表
    mapped_particles: list[MappedParticle] = field(default_factory=list)
    mapped_relations: list[MappedRelation] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "AdaptationBlueprint":
        return cls(
            blueprint_id=d.get("blueprint_id", ""),
            source_ir_id=d.get("source_ir_id", ""),
            new_topic=d.get("new_topic", ""),
            new_engine_tag=d.get("new_engine_tag", ""),
            beat_mappings=[AdaptedBeat.from_dict(b) for b in d.get("beat_mappings", [])],
            state_mappings=[AdaptedStateTransition.from_dict(s) for s in d.get("state_mappings", [])],
            style_inheritance=d.get("style_inheritance", ""),
            entities=[EntityCard.from_dict(e) for e in d.get("entities", [])],
            mapped_particles=[MappedParticle.from_dict(x) for x in d.get("mapped_particles", [])],
            mapped_relations=[MappedRelation.from_dict(x) for x in d.get("mapped_relations", [])],
        )

    def to_dict(self) -> dict:
        return {
            "blueprint_id": self.blueprint_id,
            "source_ir_id": self.source_ir_id,
            "new_topic": self.new_topic,
            "new_engine_tag": self.new_engine_tag,
            "beat_mappings": [b.to_dict() for b in self.beat_mappings],
            "state_mappings": [s.to_dict() for s in self.state_mappings],
            "style_inheritance": self.style_inheritance,
            "entities": [e.to_dict() for e in self.entities],
            "mapped_particles": [x.to_dict() for x in self.mapped_particles],
            "mapped_relations": [x.to_dict() for x in self.mapped_relations],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)
