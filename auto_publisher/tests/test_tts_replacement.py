"""TTS 치환이 정상 단어를 깨뜨리지 않는지 검증.

1인칭을 3인칭으로 바꾸는 치환이 부분문자열로 동작해 멀쩡한 문장을 부쉈다.
실측(2026-09-04) 롱폼 Hook:

    "혜택은 이대로 완전히 끝나는 것일까요?"
      → "혜택은 이대로 완전히 끝이 관점은 것일까요?"

"끝나는" 안의 "나는" 이 "이 관점은" 으로 치환됐다. 비평 LLM 이 "명백한 비문이
포함되어 도입부 신뢰도와 몰입도를 크게 해칩니다" 라고 지적했다.

오늘만 세 번째 같은 유형이다 — content_verifier(2026-09-03), video_script 의
1인칭 검사, 그리고 여기. 앞쪽 경계 (?<![가-힣]) 를 쓰면 막힌다.
"""
import pytest

from auto_publisher.video_script import _replace_for_tts


RULES = {
    "제가": "이 분석에서는",
    "저는": "이 분석은",
    "나는": "이 관점은",
    "내가": "이 분석이",
    "결론적으로": "그러니까 핵심은",
}


# ── 정상 단어를 깨뜨리지 않는다 ──────────────────────────────

@pytest.mark.parametrize("text", [
    "혜택은 이대로 완전히 끝나는 것일까요?",       # 끝나는 ← 나는
    "복리로 나타나는 차이를 봅니다.",              # 나타나는 ← 나는
    "전제가 달라지면 결론이 바뀝니다.",            # 전제가 ← 제가
    "세액공제가 적용되는 구간입니다.",             # 공제가 ← 제가
    "국내가 아니라 해외 상장입니다.",              # 국내가 ← 내가
    "이 지표는 매달 발표됩니다.",                  # 지표는 ← 저는? (안전 확인)
])
def test_does_not_corrupt_normal_words(text):
    assert _replace_for_tts(text, RULES) == text, f"멀쩡한 문장이 바뀌었다: {text}"


# ── 진짜 1인칭은 여전히 바꾼다 ───────────────────────────────

@pytest.mark.parametrize("text,expect", [
    ("제가 직접 확인했습니다.", "이 분석에서는"),
    ("저는 이렇게 봅니다.", "이 분석은"),
    ("나는 여기에 주목합니다.", "이 관점은"),
    ("내가 본 수치는 다릅니다.", "이 분석이"),
])
def test_still_replaces_real_first_person(text, expect):
    assert expect in _replace_for_tts(text, RULES)


def test_multiword_rule_still_applies():
    """여러 어절짜리 규칙은 그대로 동작해야 한다."""
    out = _replace_for_tts("결론적으로 이 구간이 중요합니다.", RULES)
    assert "그러니까 핵심은" in out


def test_empty_and_none_safe():
    assert _replace_for_tts("", RULES) == ""
    assert _replace_for_tts(None, RULES) == ""
