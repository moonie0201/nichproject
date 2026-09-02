import pytest
from auto_publisher.token_estimator import (
    estimate_tokens,
    estimate_cost,
    estimate_call,
)


class TestEstimateTokens:
    """Test word-count based token estimation."""

    def test_english_only(self):
        """English text: 1 word ≈ 1.3 tokens"""
        text = "hello world"  # 2 words
        tokens = estimate_tokens(text)
        # 2 * 1.3 = 2.6 → int(2.6) = 2
        assert tokens == 2

    def test_korean_only(self):
        """Korean text: 1 char ≈ 1.5 tokens"""
        text = "한글"  # 2 Korean chars
        tokens = estimate_tokens(text)
        # 2 * 1.5 = 3.0 → int(3.0) = 3
        assert tokens == 3

    def test_mixed_english_korean(self):
        """Mixed English and Korean text"""
        text = "Hello 한글 World"  # 2 English words + 2 Korean chars
        tokens = estimate_tokens(text)
        # English: 2 * 1.3 = 2.6 → 2
        # Korean: 2 * 1.5 = 3.0 → 3
        # Total: 5
        assert tokens == 5

    def test_empty_string(self):
        """Empty string returns 0"""
        assert estimate_tokens("") == 0

    def test_whitespace_only(self):
        """Whitespace-only string returns minimum 1"""
        assert estimate_tokens("   ") == 1

    def test_long_english_text(self):
        """Longer English text estimation"""
        text = "The quick brown fox jumps over the lazy dog"  # 9 words
        tokens = estimate_tokens(text)
        # 9 * 1.3 = 11.7 → 11
        assert tokens == 11

    def test_long_korean_text(self):
        """Longer Korean text estimation"""
        text = "이것은 한글 테스트 문장입니다"  # 13 Korean chars
        tokens = estimate_tokens(text)
        # 13 * 1.5 = 19.5 → 19
        assert tokens == 19


class TestEstimateCost:
    """Test cost calculation for different models."""

    def test_claude_haiku(self):
        """Claude Haiku pricing: $0.80 / $4 per Mtok"""
        # 1000 input tokens, 1000 output tokens
        cost = estimate_cost("claude-haiku-4-5", 1000, 1000)
        # (1000 / 1M * 0.80) + (1000 / 1M * 4.00) = 0.00080 + 0.00400 = 0.00480
        assert abs(cost - 0.00480) < 0.000001

    def test_claude_sonnet(self):
        """Claude Sonnet pricing: $3 / $15 per Mtok"""
        cost = estimate_cost("claude-sonnet-4-6", 1000, 1000)
        # (1000 / 1M * 3) + (1000 / 1M * 15) = 0.003 + 0.015 = 0.018
        assert abs(cost - 0.018) < 0.000001

    def test_claude_opus(self):
        """Claude Opus pricing: $15 / $75 per Mtok"""
        cost = estimate_cost("claude-opus-4-7", 1000, 1000)
        # (1000 / 1M * 15) + (1000 / 1M * 75) = 0.015 + 0.075 = 0.090
        assert abs(cost - 0.090) < 0.000001

    def test_gemini_3_1_pro(self):
        """Gemini 3.1 Pro pricing: $5 / $15 per Mtok"""
        cost = estimate_cost("gemini-3.1-pro-preview", 1000, 1000)
        # (1000 / 1M * 5) + (1000 / 1M * 15) = 0.005 + 0.015 = 0.020
        assert abs(cost - 0.020) < 0.000001

    def test_gemini_3_flash(self):
        """Gemini 3 Flash pricing: $0.30 / $2.50 per Mtok"""
        cost = estimate_cost("gemini-3-flash-preview", 1000, 1000)
        # (1000 / 1M * 0.30) + (1000 / 1M * 2.50) = 0.0003 + 0.0025 = 0.0028
        assert abs(cost - 0.0028) < 0.000001

    def test_gemini_2_5_pro(self):
        """Gemini 2.5 Pro pricing: $5 / $15 per Mtok"""
        cost = estimate_cost("gemini-2.5-pro", 1000, 1000)
        # (1000 / 1M * 5) + (1000 / 1M * 15) = 0.005 + 0.015 = 0.020
        assert abs(cost - 0.020) < 0.000001

    def test_gemini_2_5_flash(self):
        """Gemini 2.5 Flash pricing: $0.30 / $2.50 per Mtok"""
        cost = estimate_cost("gemini-2.5-flash", 1000, 1000)
        # (1000 / 1M * 0.30) + (1000 / 1M * 2.50) = 0.0003 + 0.0025 = 0.0028
        assert abs(cost - 0.0028) < 0.000001

    def test_unknown_model(self):
        """Unknown model returns 0.0"""
        cost = estimate_cost("unknown-model-xyz", 1000, 1000)
        assert cost == 0.0

    def test_zero_tokens(self):
        """Zero tokens returns 0.0 cost"""
        cost = estimate_cost("claude-haiku-4-5", 0, 0)
        assert cost == 0.0

    def test_large_token_counts(self):
        """Large token counts calculated correctly"""
        # 1M tokens input, 1M tokens output
        cost = estimate_cost("claude-haiku-4-5", 1_000_000, 1_000_000)
        # (1M / 1M * 0.80) + (1M / 1M * 4.00) = 0.80 + 4.00 = 4.80
        assert abs(cost - 4.80) < 0.000001


class TestEstimateCall:
    """Test complete LLM call estimation."""

    def test_anthropic_provider_routing(self):
        """Claude models routed to 'anthropic' provider"""
        result = estimate_call("Hello", "World", "claude-haiku-4-5")
        assert result["provider"] == "anthropic"
        assert result["input_tokens"] > 0
        assert result["output_tokens"] > 0
        assert result["cost_usd"] >= 0

    def test_google_provider_routing(self):
        """Gemini models routed to 'google' provider"""
        result = estimate_call("Hello", "World", "gemini-2.5-flash")
        assert result["provider"] == "google"
        assert result["input_tokens"] > 0
        assert result["output_tokens"] > 0
        assert result["cost_usd"] >= 0

    def test_estimate_call_haiku(self):
        """Haiku model cost estimation in estimate_call"""
        prompt = "Hello world"  # ~2 tokens
        response = "Hi there"  # ~2 tokens
        result = estimate_call(prompt, response, "claude-haiku-4-5")

        assert result["input_tokens"] == 2
        assert result["output_tokens"] == 2
        assert result["provider"] == "anthropic"
        # (2 / 1M * 0.80) + (2 / 1M * 4.00) ≈ 0.0000096
        assert result["cost_usd"] > 0

    def test_estimate_call_korean(self):
        """Korean text in estimate_call"""
        prompt = "안녕"  # 2 chars * 1.5 = 3 tokens
        response = "반갑습니다"  # 5 chars * 1.5 = 7.5 → 7 tokens
        result = estimate_call(prompt, response, "gemini-2.5-flash")

        assert result["input_tokens"] == 3
        assert result["output_tokens"] == 7
        assert result["provider"] == "google"
        assert result["cost_usd"] >= 0

    def test_estimate_call_mixed_content(self):
        """Mixed English and Korean content"""
        prompt = "Translate to Korean: Hello world"  # "Translate to Korean Hello world" = 4 words * 1.3 ≈ 5 tokens
        response = "안녕하세요 세계"  # 6 chars * 1.5 = 9 tokens
        result = estimate_call(prompt, response, "gemini-3-flash-preview")

        assert result["provider"] == "google"
        assert result["input_tokens"] > 0
        assert result["output_tokens"] > 0
        assert result["cost_usd"] >= 0

    def test_estimate_call_returns_dict_structure(self):
        """Returns dict with required keys"""
        result = estimate_call("prompt", "response", "claude-sonnet-4-6")

        required_keys = {"input_tokens", "output_tokens", "cost_usd", "provider"}
        assert set(result.keys()) == required_keys
        assert isinstance(result["input_tokens"], int)
        assert isinstance(result["output_tokens"], int)
        assert isinstance(result["cost_usd"], float)
        assert isinstance(result["provider"], str)

    def test_estimate_call_unknown_model(self):
        """Unknown model in estimate_call returns 0 cost"""
        result = estimate_call("prompt", "response", "unknown-model")
        assert result["provider"] == "unknown"
        assert result["cost_usd"] == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# 실제 쓰는 모델이 비용 추적에 잡히는가
#
# bridge_api 가 백엔드 이름을 그대로 모델명으로 넘겨서 Paperclip 에
# model="agy" 가 기록되고 있었다. 가격표에 없는 이름이라 비용이 늘 $0 이 되고,
# PAPERCLIP_DAILY_COST_LIMIT_USD 알림은 영원히 울리지 않는다.
# .env 의 claude-haiku-4-5-20251001 도 날짜 접미사 때문에 매칭에 실패했다.
# ─────────────────────────────────────────────────────────────────────────────

class TestActiveModelResolution:
    """설정에서 '실제로 호출되는 모델명'을 뽑아낸다."""

    def test_agy_uses_agy_model_env(self, monkeypatch):
        from auto_publisher.token_estimator import resolve_active_model
        monkeypatch.setenv("LLM_PRIMARY_BACKEND", "agy")
        monkeypatch.setenv("AGY_MODEL", "gemini-3.7-flash-low")
        assert resolve_active_model() == "gemini-3.7-flash-low"

    def test_agy_without_model_env_is_not_the_backend_name(self, monkeypatch):
        """AGY_MODEL 이 비어도 'agy' 를 모델명이라고 기록하면 안 된다."""
        from auto_publisher.token_estimator import resolve_active_model
        monkeypatch.setenv("LLM_PRIMARY_BACKEND", "agy")
        monkeypatch.delenv("AGY_MODEL", raising=False)
        assert resolve_active_model() != "agy"

    def test_claude_uses_cli_model_env(self, monkeypatch):
        from auto_publisher.token_estimator import resolve_active_model
        monkeypatch.setenv("LLM_PRIMARY_BACKEND", "claude")
        monkeypatch.setenv("CLAUDE_CLI_MODEL", "claude-haiku-4-5-20251001")
        assert resolve_active_model() == "claude-haiku-4-5-20251001"

    def test_unset_backend_does_not_default_to_removed_gemini(self, monkeypatch):
        """gemini CLI 백엔드는 2026-09-01 에 제외했다. 기본값이 그걸 가리키면
        아무도 안 쓰는 모델로 비용이 기록된다."""
        from auto_publisher.token_estimator import resolve_active_model
        monkeypatch.delenv("LLM_PRIMARY_BACKEND", raising=False)
        monkeypatch.delenv("AGY_MODEL", raising=False)
        assert "gemini-2.5" not in resolve_active_model()


class TestModelNameNormalization:
    """날짜·추론강도 접미사가 붙어도 가격표를 찾아야 한다."""

    def test_date_suffix_matches_base_price(self):
        from auto_publisher.token_estimator import estimate_cost
        pinned = estimate_cost("claude-haiku-4-5-20251001", 1_000_000, 1_000_000)
        base = estimate_cost("claude-haiku-4-5", 1_000_000, 1_000_000)
        assert pinned == base > 0, "날짜 고정 이름도 같은 모델이다"

    def test_unknown_model_still_zero(self):
        """모르는 모델을 마음대로 추정해 값을 지어내면 안 된다."""
        from auto_publisher.token_estimator import estimate_cost
        assert estimate_cost("완전히-모르는-모델", 1000, 1000) == 0.0


class TestConfiguredModelsAreAccounted:
    """설정된 모델이 비용 집계에서 조용히 사라지지 않는다."""

    def test_active_model_is_priced_or_declared_unmetered(self, monkeypatch):
        from auto_publisher.token_estimator import (
            resolve_active_model, estimate_cost, is_unmetered,
        )
        monkeypatch.setenv("LLM_PRIMARY_BACKEND", "agy")
        monkeypatch.setenv("AGY_MODEL", "gemini-3.7-flash-low")
        model = resolve_active_model()
        priced = estimate_cost(model, 1_000_000, 1_000_000) > 0
        assert priced or is_unmetered(model), (
            f"{model} 이 가격표에도 없고 정액제 선언도 없다 — 비용이 조용히 0 으로 기록된다"
        )

    def test_unmetered_is_explicit_not_accidental(self):
        """정액제라서 0 인 것과, 몰라서 0 인 것을 구분해야 한다."""
        from auto_publisher.token_estimator import is_unmetered
        assert is_unmetered("gemini-3.7-flash-low") is True
        assert is_unmetered("완전히-모르는-모델") is False
