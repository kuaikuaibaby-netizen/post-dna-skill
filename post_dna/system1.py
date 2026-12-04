"""
post_dna.system1 — System-1 决策模型客户端

定位：快、便宜、可替换的「直觉判断层」，只做两件事：

  1. classify_genre()  Step 0 体裁路由的辅助信号
  2. rank_drafts()     候选草稿排序（Step 3.5，决定哪几版送盲审）

明确不做：
  · 不做绝对 pass/fail —— 小模型校准差（Laya ECE 0.130），绝对分会误杀
  · 不做拆解/改编生成 —— 只能判分，不能生成
  · 不做确定性校验 —— 洗稿查重、粒子落地用字符串运算更可靠
  · 不做盲审 —— 它给分数不给句子位置，无法定点修复

实测依据（v1/v2/v3 人工仲裁样本）：
  Laya 421M    排序正确，离散度 3.40
  Qwen2.5-7B   三版同分 8.0，离散度 0 —— 生成式模型打分回归众数
  → 相对排序用 typed-score 模型，不用生成式

所有阈值与端点从 config/system1.yaml 读取，代码零硬编码。
"""

from __future__ import annotations

import json
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


def _load_config() -> dict:
    """从 config/system1.yaml 加载配置。缺失直接报错，不兜底。"""
    from post_dna.paths import CONFIG_DIR
    import yaml
    path = CONFIG_DIR / "system1.yaml"
    if not path.exists():
        raise FileNotFoundError(f"缺少 System-1 配置: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not data or "system1" not in data:
        raise ValueError("system1.yaml 格式错误，缺少 system1: 节")
    return data["system1"]


@dataclass
class System1Client:
    """可替换的 System-1 客户端。

    目前 backend=laya（convaiinnovations/laya，421M ModernBERT）。
    换 Kev / Clef 只需改 system1.yaml 的 endpoint + backend 类型，代码不动。
    """

    backend: str = "laya"
    endpoint: str = ""
    timeout: float = 30.0
    schema: str = "viral"

    @classmethod
    def from_config(cls) -> "System1Client":
        cfg = _load_config()
        active = cfg.get("active")
        backends = cfg.get("backends", {})
        if active not in backends:
            raise KeyError(f"system1.yaml 未定义 active backend「{active}」")
        b = backends[active]
        return cls(
            backend=active,
            endpoint=b["endpoint"],
            timeout=float(b.get("timeout", 30)),
            schema=b.get("schema", "viral"),
        )

    # ── 底层调用 ──

    def _post(self, payload: dict) -> dict:
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())

    # ── 公开 API ──

    def score(self, text: str) -> dict:
        """对一段文本做多维打分。

        返回 {"total": float, "dims": {name: float}, "backend": str}
        调用失败返回 {"error": ...}，不抛异常——排序环节容错优先。
        """
        try:
            if self.backend == "laya":
                r = self._post({"state": {"text": text}, "schema": self.schema})
                return {
                    "backend": self.backend,
                    "total": float(r.get("total", 0)),
                    "dims": r.get("scores", {}),
                }
            # 预留：Kev / Clef 走 /v1/systemone 协议
            r = self._post({"state": {"text": text}, "schema": self.schema})
            return {
                "backend": self.backend,
                "total": float(r.get("total", 0)),
                "dims": r.get("scores", r.get("answers", {})),
            }
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as e:
            return {"backend": self.backend, "error": f"{type(e).__name__}: {e}",
                    "total": 0.0, "dims": {}}

    def rank(self, items: list[tuple[str, str]]) -> list[dict]:
        """给候选草稿排序。

        Args:
            items: [(name, text), ...]

        Returns:
            按 total 降序的列表，每项含 name / total / spread / dims
        """
        scored = []
        for name, text in items:
            r = self.score(text)
            scored.append({
                "name": name,
                "total": r.get("total", 0.0),
                "dims": r.get("dims", {}),
                "error": r.get("error"),
            })
        scored.sort(key=lambda x: x["total"], reverse=True)

        # 离散度：低于阈值说明这个 backend 在本批样本上没有分辨力
        totals = [x["total"] for x in scored if not x.get("error")]
        spread = (max(totals) - min(totals)) if len(totals) >= 2 else 0.0
        cfg = _load_config()
        min_spread = float(cfg.get("min_spread", 0.5))
        for x in scored:
            x["spread"] = round(spread, 2)
            x["degenerate"] = spread < min_spread
        return scored

    def healthy(self) -> bool:
        """探测后端是否可用。"""
        return "error" not in self.score("健康检查")


# ── 模块级快捷函数 ──

def rank_drafts(items: list[tuple[str, str]]) -> list[dict]:
    return System1Client.from_config().rank(items)


def score_text(text: str) -> dict:
    return System1Client.from_config().score(text)