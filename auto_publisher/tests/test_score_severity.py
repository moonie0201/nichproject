"""품질 점수의 위반 등급 구분 검증.

2026-09-04 이전에는 모든 verify_issue 를 일률적으로 10점씩 깎고 최대 40점에서
멈췄다. 그 결과:

  - 문장이 63자인 것과 금융 권유 표현을 쓴 것이 같은 -10점이었다.
  - 4건이면 이미 상한이라, 그 뒤로는 아무리 나빠져도 점수가 같았다.
  - 반대로 문장 길이 위반만 5건이어도 60점이 상한이라, 사실 오류가 하나도
    없는 대본이 목표 90점에 닿을 수 없었다.

실측(2026-09-03) 롱폼 대본이 정확히 그 경우였다. rule_score 52점의 감점이
전부 "문장 60자 초과" 하나였고, 문장 길이를 절반으로 줄여도 상한에 걸려
점수가 움직이지 않았다. 개선해도 안 움직이는 지표는 나침반이 못 된다.

ChatGPT High 권고: severity 와 frequency 를 구분하고, 카테고리별 상한을 두고,
자동 교정 가능한 위반(문장 길이)은 크게 벌하지 않는다.
"""
import pytest

from auto_publisher.video_script import _score_rules, classify_issue


BASE = {
    "chapters": [{"start_sec": 0, "title": "A", "text": "내용이다. " * 30, "chart": None}],
    "hook_text": "훅입니다.",
    "cta_text": "이어집니다.",
    "source_data_points": [],
}


def _score(issues):
    return _score_rules(dict(BASE), list(issues))[0]


# ── 등급 분류 ────────────────────────────────────────────────

@pytest.mark.parametrize("issue,expected", [
    ("금융 권유 표현 발견: '매수하세요'", "critical"),
    ("스크립트 금융 권유 패턴 발견: '지금 사야'", "critical"),
    ("1인칭 표현 발견: '제가 '", "major"),
    ("레거시 페르소나 발견: '이재훈'", "major"),
    ("리스크 파트 부족", "major"),
    ("핵심 숫자 부족", "major"),
    ("교과서 문체 발견: '결론적으로'", "medium"),
    ("마지막 CTA 약함", "medium"),
    ("훅에 시청 유인 문구 부족", "medium"),
    ("본문 마크다운 누출: **", "minor"),
    ("문장 과장(63자): 어쩌구…", "minor"),
    ("스크립트 너무 짧음: 합산 100자", "major"),
    ("챕터 타임스탬프 불일치: 1번째", "minor"),
])
def test_issue_classification(issue, expected):
    assert classify_issue(issue) == expected


def test_unknown_issue_defaults_to_medium():
    """분류에 없는 새 규칙이 생겨도 조용히 0점 감점이 되면 안 된다."""
    assert classify_issue("듣도 보도 못한 새 위반") == "medium"


# ── 감점: 심각도가 반영돼야 한다 ─────────────────────────────

def test_critical_hurts_more_than_minor():
    critical = _score(["금융 권유 표현 발견: '매수하세요'"])
    minor = _score(["문장 과장(63자): 어쩌구…"])
    assert critical < minor - 10, f"권유 표현({critical})이 긴 문장({minor})보다 훨씬 아파야 한다"


def test_single_critical_blocks_target_score():
    """사실·규제 위반이 하나만 있어도 목표 90점에 닿으면 안 된다."""
    assert _score(["금융 권유 표현 발견: '매수하세요'"]) < 90


def test_only_sentence_length_can_still_reach_target():
    """문장 길이만 몇 건 어긴 대본은 목표 근처까지 갈 수 있어야 한다.

    자동 교정 가능한 위반으로 90점을 막으면 개선 유인이 사라진다.
    """
    assert _score(["문장 과장(63자): a…", "문장 과장(65자): b…", "문장 과장(70자): c…"]) >= 90


# ── 상한: 개선이 점수에 반영돼야 한다 ────────────────────────

def test_readability_cap_limits_length_penalty():
    """문장 길이가 아무리 많아도 가독성 카테고리 상한을 넘겨 깎지 않는다."""
    many = [f"문장 과장({60+i}자): x…" for i in range(20)]
    assert _score(many) >= 85


def test_more_violations_still_lower_score():
    """상한 안에서는 위반이 늘수록 점수가 내려가야 한다 — 그래야 개선이 보인다."""
    few = _score([f"문장 과장({60+i}자): x…" for i in range(2)])
    many = _score([f"문장 과장({60+i}자): x…" for i in range(8)])
    assert many < few, "상한에 닿기 전까지는 건수가 반영돼야 한다"


def test_score_never_negative():
    assert _score(["금융 권유 표현 발견: '매수'"] * 30) >= 0


def test_clean_script_scores_full():
    assert _score([]) == 100


# ── 위반 건수가 실제와 맞아야 한다 ───────────────────────────
#
# 문장 길이 검사가 챕터마다 break 로 빠져나가 챕터당 1건만 보고했다.
# 실측(2026-09-03): 실제 60자 초과 17개인데 5건으로 집계됐다. 상한 40점에
# 걸려 있어 차이가 안 보였지만, 등급제로 바꾸면 건수가 점수에 직접 반영되므로
# 정확히 세야 한다.

def test_all_long_sentences_are_reported():
    from auto_publisher.video_script import _verify_video_script
    long_a = "가나다라마바사아자차카타파하" * 5      # 70자
    long_b = "일이삼사오육칠팔구십일이삼사오" * 5     # 70자
    script = {
        "title": "t",
        "chapters": [
            {"start_sec": 0, "title": "A",
             "text": f"{long_a}. {long_b}. 짧은 문장이다.", "chart": None},
            {"start_sec": 60, "title": "B",
             "text": f"{long_a}. {long_b}.", "chart": None},
        ],
        "total_duration_sec": 60,
        "hook_text": "훅", "cta_text": "CTA",
    }
    _ok, issues = _verify_video_script(script, "ko")
    long_hits = [i for i in issues if "문장 과장" in i]
    assert len(long_hits) == 4, f"챕터당 2건씩 총 4건이어야 한다: {len(long_hits)}건"
