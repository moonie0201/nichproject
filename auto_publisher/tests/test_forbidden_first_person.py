"""1인칭 금지어가 다른 단어를 오탐하지 않는지 검증한다.

금지어를 단순 부분 문자열로 찾으면 "제가 " 가 "규제가 ", "공제가 ", "세제가 "
안에서 걸린다. 금융 글에서 ~제가 로 끝나는 단어(규제·공제·세제)는 피할 수
없으므로, 어떤 모델도 이 검사를 통과하지 못한다.

실측(2026-09-03): 같은 토픽을 low/medium 으로 생성했더니 둘 다 재시도를
2회 다 쓰고 실패했는데, 위반이라고 잡힌 것이 전부 오탐이었다.

    "나타나는 자산"       → "나는 " 오탐
    "규제가 적용되므로"    → "제가 " 오탐
    "세액공제가 발생하며"  → "제가 " 오탐

글 1편당 LLM 호출이 3배로 나가고 있었다. 모델을 바꿔도 줄지 않는다.
"""
import pytest

from auto_publisher.content_verifier import verify_rule_based


def _banned_hits(text):
    """규칙 검증이 1인칭으로 잡아내는 항목만 추린다."""
    from auto_publisher import content_verifier as cv
    post = {
        "title": "ISA 만기 자금 정리",
        "content_html": f"<p>{text}</p>",
        "meta_description": "설명",
        "tags": ["ISA"],
        "primary_keyword": "ISA 만기",
    }
    ok, issues, warnings = cv.verify_rule_based(post, None, "ko", min_len=0)
    return [i for i in issues
            if "금지어" in i and any(w in i for w in ("나는", "제가", "내가", "저는"))]


# ── 오탐: 다른 단어 안에 우연히 포함된 경우 ──────────────────

@pytest.mark.parametrize("text", [
    "규제가 적용되므로 안전자산 비중을 확인해야 한다.",
    "세액공제가 발생하며 한도는 300만원이다.",
    "세제가 개편되면 조건이 달라진다.",
    "복리 효과로 나타나는 자산 격차를 보여준다.",
    "통제가 어려운 변수는 환율이다.",
    "면제가 적용되는 구간을 확인한다.",
])
def test_no_false_positive_on_common_finance_words(text):
    """금융 글에서 흔한 단어를 1인칭으로 잡으면 안 된다."""
    assert _banned_hits(text) == [], f"오탐: {text}"


# ── 진짜 1인칭은 여전히 잡아야 한다 ──────────────────────────

@pytest.mark.parametrize("text", [
    "제가 직접 계좌를 옮겨 봤습니다.",
    "나는 이 상품을 3년째 보유하고 있다.",
    "저는 연금저축을 먼저 채웁니다.",
    "내가 겪은 사례를 소개한다.",
])
def test_real_first_person_still_caught(text):
    """오탐을 없애려다 진짜 위반까지 놓치면 안 된다."""
    assert _banned_hits(text), f"놓침: {text}"


def test_sentence_start_first_person_caught():
    """문장 첫머리의 1인칭도 잡아야 한다."""
    assert _banned_hits("제가 보기에는 연금저축이 낫다.")


# ── 맺음말 상투구 vs 정상 어휘 ────────────────────────────────
#
# "이상으로", "마치며" 같은 항목은 맺음말 상투구("이상으로 마치겠습니다")를
# 잡으려고 넣었다. 그런데 같은 글자가 정상 문장에도 나온다.
#
#   "보유 기간이 20년 이상으로 길어질수록…"   ← 정상 비교 표현
#   "250만원 이상으로 실현하면…"              ← 세금 글에서 필수 표현
#
# 앞쪽 경계 (?<![가-힣]) 만으로는 못 막는다 — 앞이 공백이라 통과한다.
# 세금·투자 글에서 금액·기간 비교는 피할 수 없으므로 오탐이 반복된다.

def test_comparative_isang_is_not_closing_cliche():
    """'N 이상으로 ~하다' 는 비교 표현이지 맺음말이 아니다."""
    assert _banned_hits_all("보유 기간이 20년 이상으로 길어질수록 복리가 커진다.") == []
    assert _banned_hits_all("차익을 250만원 이상으로 실현하면 세금이 붙는다.") == []


def test_real_closing_cliche_still_caught():
    """진짜 맺음말 상투구는 그대로 잡아야 한다."""
    assert _banned_hits_all("이상으로 오늘 내용을 마치겠습니다.")
    assert _banned_hits_all("이상으로 정리를 마칩니다.")


def _banned_hits_all(text):
    """1인칭 외 금지어까지 포함해 잡힌 항목을 돌려준다."""
    from auto_publisher import content_verifier as cv
    post = {
        "title": "해외주식 양도소득세 정리",
        "content_html": f"<p>{text}</p>",
        "meta_description": "설명",
        "tags": ["양도소득세"],
        "primary_keyword": "양도소득세",
    }
    ok, issues, warnings = cv.verify_rule_based(post, None, "ko", min_len=0)
    return [i for i in issues if "금지어" in i]
