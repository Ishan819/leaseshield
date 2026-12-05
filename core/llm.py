"""ASI:One LLM client (OpenAI-compatible). Returns None on any failure so callers can fall back."""
import asyncio
import json
import re
from typing import Any, Optional

import config

_client = None


def enabled() -> bool:
    return bool(config.ASI_ONE_API_KEY)


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        _client = OpenAI(api_key=config.ASI_ONE_API_KEY, base_url=config.ASI_ONE_BASE_URL)
    return _client


async def chat(system: str, user: str, max_tokens: int = 700, temperature: float = 0.2) -> Optional[str]:
    if not enabled():
        return None
    try:
        r = await asyncio.wait_for(
            asyncio.to_thread(
                _get_client().chat.completions.create,
                model=config.ASI_ONE_MODEL,
                temperature=temperature,
                max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            ),
            timeout=config.LLM_TIMEOUT_SECONDS,
        )
        return (r.choices[0].message.content or "").strip() or None
    except Exception as exc:  # network, auth, timeout, rate limit
        print(f"[LeaseShield] LLM call failed, using rule engine only: {exc!r}")
        return None


def parse_json(text: Optional[str]) -> Any:
    """Pull the first JSON array/object out of an LLM reply (handles ```json fences)."""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidate = fenced.group(1) if fenced else text
    for opener, closer in (("[", "]"), ("{", "}")):
        start, end = candidate.find(opener), candidate.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(candidate[start : end + 1])
            except json.JSONDecodeError:
                continue
    return None
