"""
post_dna.paths — 路径解析（独立于 agent-source）

优先级：
  1. POST_DNA_ROOT 环境变量 → 使用其下的 config/
  2. skill 自身的 config/ 目录
  3. 自动探测 agent-source 仓库（兼容旧项目）
"""

from pathlib import Path
import os

SKILL_ROOT = Path(__file__).resolve().parent.parent


def _find_config_dir() -> Path:
    """按优先级查找 config 目录"""
    # 1. 环境变量
    env_root = os.getenv("POST_DNA_ROOT")
    if env_root:
        p = Path(env_root)
        if (p / "config").is_dir():
            return p / "config"

    # 2. skill 自身
    if (SKILL_ROOT / "config").is_dir():
        return SKILL_ROOT / "config"

    # 3. 自动探测 agent-source 仓库
    for candidate in [Path.cwd(), *Path.cwd().parents, SKILL_ROOT]:
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        if (candidate / "agent_source" / "post_dna" / "models.py").is_file():
            return candidate / "config"

    # 最终兜底：skill 自身的 config
    return SKILL_ROOT / "config"


CONFIG_DIR = _find_config_dir()
DNA_LIBRARY = CONFIG_DIR / "dna_library"
PROMPTS_DIR = CONFIG_DIR / "prompts"
POST_DNA_DECONSTRUCTOR_PROMPT = PROMPTS_DIR / "post_dna_deconstructor.md"
POST_DNA_REPAIR_PROMPT = PROMPTS_DIR / "post_dna_repair.md"


def ensure_dirs():
    DNA_LIBRARY.mkdir(parents=True, exist_ok=True)
    PROMPTS_DIR.mkdir(parents=True, exist_ok=True)