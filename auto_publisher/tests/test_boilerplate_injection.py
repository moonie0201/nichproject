"""주제 무관 상투구 주입 검증.

editorial_score 를 깎던 지적 셋이 있었다.

    "리스크 챕터 말미에 세제/연금 주제와 동떨어진 기계적 템플릿 문장
     ('실적과 금리 변수가 동시에 뒤집히는 구간')이 삽입됨"
    "Hook 과 CTA 에 '끝까지 보면 데이터가 어디서 갈리는지 알게 됩니다' 같은
     정형 문구가 반복됨"

few-shot 예시에서 복사된 줄 알았는데 아니었다. _postprocess_long_script 가
세 문장을 코드로 직접 갖다 붙이고 있었다. 그래서 ISA 세금 대본에 "실적과
금리 변수" 가 나온다 — LLM 의 잘못이 아니다.

주입 자체를 없애면 훅 유인·CTA·반론이 통째로 빠질 수 있으므로, 주제에 맞게
쓰였는지를 검사해 없을 때만 채우고 문구는 주제어를 반영한다.
"""
import pytest

from auto_publisher.video_script import ensure_narrative_beats


def _chs(*texts):
    return [{"start_sec": i * 60, "title": f"C{i}", "text": t, "chart": None}
            for i, t in enumerate(texts)]


# ── 주제 무관 문구를 붙이지 않는다 ───────────────────────────

def test_does_not_inject_stock_market_phrase_into_tax_topic():
    """세금 주제에 '실적과 금리 변수' 를 갖다 붙이면 안 된다."""
    chs = _chs("ISA 만기 자금 이야기입니다.",
               "세액공제 한도를 봅니다.",
               "정리하겠습니다.")
    out = ensure_narrative_beats(chs, topic="ISA 만기 자금 연금계좌 이전", lang="ko")
    joined = " ".join(c["text"] for c in out)
    assert "실적과 금리 변수" not in joined
    assert "데이터가 어디서 갈리는지" not in joined


def test_injected_text_mentions_the_topic():
    """채워 넣는 문장은 그 대본의 주제를 담아야 한다."""
    chs = _chs("본문입니다.", "본문입니다.", "본문입니다.")
    out = ensure_narrative_beats(chs, topic="해외 ETF 양도소득세", lang="ko")
    joined = " ".join(c["text"] for c in out)
    assert "해외 ETF 양도소득세" in joined


# ── 필요한 요소는 여전히 채운다 ──────────────────────────────

def test_adds_watch_incentive_when_missing():
    chs = _chs("숫자만 나열합니다.", "본문", "마무리")
    out = ensure_narrative_beats(chs, topic="배당 재투자", lang="ko")
    assert len(out[0]["text"]) > len(chs[0]["text"]), "훅에 시청 유인을 채운다"


def test_adds_cta_when_missing():
    chs = _chs("훅", "본문", "끝입니다.")
    out = ensure_narrative_beats(chs, topic="배당 재투자", lang="ko")
    assert "블로그" in out[-1]["text"]


def test_adds_counterpoint_when_missing():
    chs = _chs("훅", "본문", "마무리")
    out = ensure_narrative_beats(chs, topic="배당 재투자", lang="ko")
    joined = " ".join(c["text"] for c in out)
    # 문구는 주제어를 담아 매번 달라지므로 특정 표현이 아니라 "반론이 있는가"를 본다
    assert any(k in joined for k in ("뒤집힐", "틀릴 수 있", "달라지", "반대")), joined


# ── 이미 있으면 덧붙이지 않는다 ──────────────────────────────

def test_does_not_duplicate_existing_incentive():
    chs = _chs("이 영상을 끝까지 보면 판단 기준이 잡힙니다.", "본문", "블로그에서 이어집니다. 다만 틀릴 수 있는 경우도 있습니다.")
    out = ensure_narrative_beats(chs, topic="배당 재투자", lang="ko")
    assert out[0]["text"] == chs[0]["text"], "이미 유인이 있으면 그대로 둔다"


def test_empty_chapters_is_safe():
    assert ensure_narrative_beats([], topic="아무거나", lang="ko") == []


def test_single_chapter_does_not_crash():
    out = ensure_narrative_beats(_chs("하나뿐입니다."), topic="배당", lang="ko")
    assert len(out) == 1


# ── 1인칭 오탐 (영상 검증) ───────────────────────────────────
#
# content_verifier 에서 2026-09-03 에 고친 것과 같은 유형이 video_script 에도
# 있었다. "전제가 달라지면" 의 "제가" 를 1인칭으로 잡는다. 금융·세무 글에서
# ~제가 로 끝나는 단어(전제·규제·공제·세제)는 피할 수 없다.

@pytest.mark.parametrize("text", [
    "전제가 달라지면 결론은 뒤집힙니다.",
    "규제가 바뀌면 한도도 달라집니다.",
    "세액공제가 적용되는 구간입니다.",
    "국내가 아니라 해외 상장입니다.",
    "복리로 나타나는 차이를 봅니다.",
])
def test_no_false_positive_first_person_in_video(text):
    from auto_publisher.video_script import _verify_video_script
    script = {
        "title": "t",
        "chapters": [{"start_sec": 0, "title": "A", "text": text * 8, "chart": None}],
        "total_duration_sec": 60,
        "hook_text": "끝까지 보면 기준이 잡힙니다.",
        "cta_text": "블로그에서 이어집니다.",
    }
    _ok, issues = _verify_video_script(script, "ko")
    assert [i for i in issues if "1인칭" in i] == [], f"오탐: {text}"


@pytest.mark.parametrize("text", [
    "제가 직접 계좌를 옮겨 봤습니다.",
    "저는 연금저축을 먼저 채웁니다.",
    "내가 겪은 사례입니다.",
    "나는 이 상품을 3년 보유했습니다.",
])
def test_real_first_person_still_caught_in_video(text):
    from auto_publisher.video_script import _verify_video_script
    script = {
        "title": "t",
        "chapters": [{"start_sec": 0, "title": "A", "text": text * 8, "chart": None}],
        "total_duration_sec": 60,
        "hook_text": "끝까지 보면 기준이 잡힙니다.",
        "cta_text": "블로그에서 이어집니다.",
    }
    _ok, issues = _verify_video_script(script, "ko")
    assert [i for i in issues if "1인칭" in i], f"놓침: {text}"


# ── 주제어는 짧아야 한다 ─────────────────────────────────────
#
# 2026-09-04 1차 수정에서 고정 문자열 대신 topic 을 넣었더니, topic 이 블로그
# 원제목 전체라 긴 문장이 세 곳에 그대로 박혔다.
#
#   "ISA 만기 60일 놓쳤을 때 확인할 4가지, 끝까지 보면…"
#   "다만 ISA 만기 60일 놓쳤을 때 확인할 4가지에서 전제가 달라지면…"
#   "ISA 만기 60일 놓쳤을 때 확인할 4가지의 전체 계산과 근거는…"
#
# 비평 LLM 이 "Reference Title 이 기계식 템플릿 문구로 부자연스럽게 삽입됨"
# 이라고 지적했다. 고정 문구를 없앴더니 이번엔 제목이 그 자리를 차지했다.

from auto_publisher.video_script import topic_keyword


@pytest.mark.parametrize("title,expect_max", [
    ("ISA 만기 60일 놓쳤을 때 확인할 4가지 체크리스트", 12),
    ("해외 ETF 양도소득세 250만원 공제를 제대로 쓰는 법", 12),
    ("적립식 투자에서 총수익률을 원금에 곱하면 안 되는 이유", 12),
])
def test_topic_keyword_is_short(title, expect_max):
    kw = topic_keyword(title)
    assert 0 < len(kw) <= expect_max, f"{title} → {kw} ({len(kw)}자)"


def test_topic_keyword_keeps_core_subject():
    """짧게 줄이되 무엇에 관한 글인지는 남아야 한다."""
    assert "ISA" in topic_keyword("ISA 만기 60일 놓쳤을 때 확인할 4가지 체크리스트")
    assert "ETF" in topic_keyword("해외 ETF 양도소득세 250만원 공제를 제대로 쓰는 법")


def test_topic_keyword_drops_question_and_suffix():
    """물음표·부제(콜론 뒤)는 버린다."""
    kw = topic_keyword("ISA 만기 60일 놓쳤다면? 세액공제 300만원 살리는 4단계 전략")
    assert "?" not in kw and "살리는" not in kw


def test_topic_keyword_handles_empty():
    assert topic_keyword("") 
    assert topic_keyword(None)


def test_injected_beats_do_not_repeat_full_title():
    """세 자리에 같은 긴 문장이 반복되면 안 된다."""
    long_title = "ISA 만기 60일 놓쳤을 때 확인할 4가지 체크리스트"
    chs = _chs("훅입니다.", "본문입니다.", "마무리입니다.")
    out = ensure_narrative_beats(chs, topic=long_title, lang="ko")
    joined = " ".join(c["text"] for c in out)
    assert joined.count(long_title) == 0, "원제목 전체가 들어가면 안 된다"


def test_topic_keyword_strips_trailing_particle():
    """어절 단위로 자르면 조사가 딸려 온다. '적립식 투자에서의 전체 계산'처럼
    조사가 겹치면 문장이 어색해진다."""
    assert not topic_keyword("적립식 투자에서 총수익률을 원금에 곱하면 안 되는 이유").endswith("에서")
    assert not topic_keyword("초보 배당 투자자가 놓치는 함정").endswith("가")
    assert not topic_keyword("연금저축을 먼저 채우는 이유").endswith("을")


def test_topic_keyword_does_not_strip_particle_inside_word():
    """단어 자체가 조사로 끝나는 것처럼 보여도 자르면 안 된다."""
    # '가'로 끝나지만 국가는 온전한 명사다
    assert topic_keyword("국가 연금제도") == "국가 연금제도"
