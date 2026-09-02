"""
Token estimation and cost calculation for LLM CLI subprocess calls.

Provides word-count based token estimation for Claude and Gemini models,
since CLI subprocess output doesn't include token counts.
"""

import logging
import os
import re

logger = logging.getLogger(__name__)

# Model pricing (per million tokens: input / output)
MODEL_PRICING = {
    "claude-haiku-4-5": {"input": 0.80, "output": 4.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-opus-4-7": {"input": 15.00, "output": 75.00},
    "gemini-3.1-pro-preview": {"input": 5.00, "output": 15.00},
    "gemini-3-flash-preview": {"input": 0.30, "output": 2.50},
    "gemini-2.5-pro": {"input": 5.00, "output": 15.00},
    "gemini-2.5-flash": {"input": 0.30, "output": 2.50},
}


def estimate_tokens(text: str) -> int:
    """
    Estimate token count using word-count approximation.

    Heuristic:
    - English: 1 word ≈ 1.3 tokens
    - Korean/CJK (U+AC00~U+D7A3): 1 char ≈ 1.5 tokens

    Args:
        text: Input text (English or Korean/CJK mixed)

    Returns:
        Estimated token count
    """
    if not text:
        return 0

    # Count Korean characters (가-힣 range: U+AC00 to U+D7A3)
    korean_chars = len(re.findall(r"[가-힣]", text))

    # Count English words (sequences of alphanumeric + hyphens, apostrophes)
    english_words = len(re.findall(r"\b[a-zA-Z0-9\-']+\b", text))

    # Count other CJK characters (Chinese, Japanese)
    other_cjk = len(re.findall(r"[一-鿿぀-ゟ゠-ヿ]", text))

    # Token estimation
    korean_tokens = int(korean_chars * 1.5)
    english_tokens = int(english_words * 1.3)
    other_cjk_tokens = int(other_cjk * 1.5)

    total = korean_tokens + english_tokens + other_cjk_tokens

    # Minimum 1 token for non-empty text
    return max(1, total)


# agy CLI 는 구독 정액제라 호출당 과금이 아니다. 여기 있는 모델은 비용이
# 0 으로 잡히는 게 맞다 — 다만 "정액제라서 0" 과 "가격을 몰라서 0" 은 반드시
# 구분해야 한다. 후자를 방치했다가 Paperclip 비용 알림이 통째로 죽어 있었다.
# 정액제에서 진짜 감시해야 할 것은 USD 가 아니라 토큰 사용량(한도)이다.
UNMETERED_MODELS = {
    "gemini-3.7-flash-high", "gemini-3.7-flash-medium", "gemini-3.7-flash-low",
    "gemini-3.6-flash-high", "gemini-3.6-flash-medium", "gemini-3.6-flash-low",
    "gemini-3.1-pro-high", "gemini-3.1-pro-low",
    "claude-opus-4-6-thinking", "gpt-oss-120b-medium",
    "ollama",
}

# LLM_PRIMARY_BACKEND 가 없을 때의 기본. content_generator 와 같은 값을 쓴다.
_DEFAULT_BACKEND = "agy"
# AGY_MODEL 을 지정하지 않으면 agy 기본값이 쓰이는데 그게 무엇인지 기록에
# 남지 않는다. 알 수 없음을 이름으로 드러내 "agy" 같은 백엔드 이름이 모델명
# 자리에 들어가는 일을 막는다.
_UNKNOWN_AGY_MODEL = "agy-default-unknown"


def is_unmetered(model: str) -> bool:
    """정액제(구독)로 쓰는 모델인가. 비용 0 이 의도된 것인지 판별한다."""
    return normalize_model(model) in UNMETERED_MODELS


def normalize_model(model: str) -> str:
    """가격표 조회용 이름으로 정규화한다.

    claude-haiku-4-5-20251001 처럼 날짜로 고정한 이름도 같은 모델이다.
    이 접미사 때문에 .env 의 실제 설정값이 가격표를 못 찾아 비용이 0 이었다.
    """
    m = (model or "").strip()
    return re.sub(r"-\d{8}$", "", m)


def resolve_active_model() -> str:
    """설정에서 '실제로 호출되는 모델명' 을 돌려준다.

    bridge_api 가 백엔드 이름을 그대로 모델명으로 넘겨 Paperclip 에
    model="agy" 가 기록되고 있었다. 백엔드와 모델은 다른 층위다.
    """
    backend = os.getenv("LLM_PRIMARY_BACKEND", _DEFAULT_BACKEND).strip().lower()
    if backend == "agy":
        return os.getenv("AGY_MODEL", "").strip() or _UNKNOWN_AGY_MODEL
    if backend == "claude":
        return os.getenv("CLAUDE_CLI_MODEL", "").strip() or "claude-haiku-4-5"
    if backend == "gemini":
        return os.getenv("GEMINI_CLI_MODEL", "").strip() or "gemini-2.5-flash"
    if backend == "ollama":
        return os.getenv("OLLAMA_MODEL", "").strip() or "ollama"
    return backend


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """
    Calculate cost in USD for LLM call.

    Args:
        model: Model name (e.g., "claude-haiku-4-5", "gemini-2.5-flash")
        input_tokens: Estimated input token count
        output_tokens: Estimated output token count

    Returns:
        Cost in USD. Returns 0.0 for unknown models.
    """
    key = normalize_model(model)
    if key not in MODEL_PRICING:
        if is_unmetered(key):
            # 정액제 — 호출당 과금이 없다. 경고할 일이 아니다.
            return 0.0
        logger.warning(f"Unknown model: {model}. Returning cost 0.0")
        return 0.0

    pricing = MODEL_PRICING[key]

    # Convert to millions for pricing calculation
    input_cost = (input_tokens / 1_000_000) * pricing["input"]
    output_cost = (output_tokens / 1_000_000) * pricing["output"]

    return round(input_cost + output_cost, 6)


def estimate_call(prompt: str, response: str, model: str) -> dict:
    """
    Estimate tokens and cost for a single LLM call.

    Args:
        prompt: Input prompt text
        response: LLM response text
        model: Model name

    Returns:
        Dict with keys:
        - input_tokens: Estimated prompt tokens
        - output_tokens: Estimated response tokens
        - cost_usd: Total cost in USD
        - provider: 'anthropic' or 'google' (or other based on model)
    """
    input_tokens = estimate_tokens(prompt)
    output_tokens = estimate_tokens(response)
    cost_usd = estimate_cost(model, input_tokens, output_tokens)

    # Determine provider from model name
    if model.startswith("claude-"):
        provider = "anthropic"
    elif model.startswith("gemini-"):
        provider = "google"
    else:
        provider = "unknown"

    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "provider": provider,
    }
