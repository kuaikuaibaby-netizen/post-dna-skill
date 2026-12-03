"""
LLM Client — Qwen Coding (Anthropic 协议，直接 HTTP)

环境变量：
  CCS_CODING_API_KEY       — API key（必需）
  AGENT_SOURCE_LLM_ENDPOINT — endpoint（可选，默认 coding.dashscope）
  AGENT_SOURCE_MODEL        — model name（可选，默认 qwen3.7-plus）
  AGENT_SOURCE_LLM_TIMEOUT  — 超时秒数（可选，默认 180）
"""

import os
import json
from pathlib import Path
import httpx2


def _load_env():
    """自动加载 .env（幂等）"""
    for root in [
        Path(__file__).resolve().parent.parent,
        Path.cwd(),
    ]:
        env_path = root / ".env"
        if not env_path.exists():
            continue
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k and v and k not in os.environ:
                os.environ[k] = v.strip()


_load_env()

QWEN_ENDPOINT = os.getenv(
    "AGENT_SOURCE_LLM_ENDPOINT",
    "https://coding.dashscope.aliyuncs.com/apps/anthropic/v1/messages",
)
QWEN_MODEL = os.getenv("AGENT_SOURCE_MODEL", "qwen3.7-plus")
LLM_TIMEOUT = float(os.getenv("AGENT_SOURCE_LLM_TIMEOUT", "180"))


async def llm_chat(
    system_prompt: str,
    user_message: str,
    model: str = None,
    temperature: float = 0.72,
    max_tokens: int = 2000,
) -> str:
    """调用 Qwen Coding API"""
    api_key = os.getenv("CCS_CODING_API_KEY", "")
    model_name = model or os.getenv("AGENT_SOURCE_MODEL", QWEN_MODEL)

    payload = {
        "model": model_name,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": user_message}],
        "thinking": {"type": "disabled"},
    }
    if system_prompt:
        payload["system"] = system_prompt

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
    }

    transport = httpx2.AsyncHTTPTransport(proxy=None)
    async with httpx2.AsyncClient(transport=transport, timeout=LLM_TIMEOUT) as client:
        resp = await client.post(
            QWEN_ENDPOINT,
            headers=headers,
            content=json.dumps(payload).encode("utf-8"),
        )
        resp.raise_for_status()
        data = resp.json()

    for block in data.get("content", []):
        if block.get("type") == "text":
            return block.get("text", "").strip()

    return str(data.get("content", ""))