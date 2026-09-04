"""어투 통일과 데이터 누출 검증.

실측(2026-09-04) 롱폼에서 두 문제가 남았다.

① 체크포인트 4 챕터가 통째로 평서체였다(경어 0 : 평서 7). 탐지는 7건 잡았고
   재작성도 돌았는데 고쳐지지 않았다. 어투는 문장 길이처럼 기계적으로 교정
   가능한 문제다 — 지적하고 재생성을 기다릴 게 아니라 코드로 바꾼다.

② research_pack(13건), source_data_points(10건), fallback_visual_plan(2건)에
   URL 파라미터(cntntsId=7875, mi=6449)가 남아 있다. strip_unspeakable 을
   챕터 텍스트에만 적용했다. 비평 LLM 이 "URL 파라미터가 유의미한 수치
   데이터처럼 노출되는 데이터 정제 오류" 라고 지적했다.
"""
import pytest

from auto_publisher.video_script import normalize_ending_style, split_sentences_ko


# ── ① 어투 통일 ─────────────────────────────────────────────

@pytest.mark.parametrize("plain,polite", [
    ("자금 유동성을 종합 검토해야 한다.", "종합 검토해야 합니다."),
    ("항상 최선의 선택은 아니기 때문이다.", "아니기 때문입니다."),
    ("무리하게 묶어두면 안 된다.", "안 됩니다."),
    ("추가 공제 특례가 사라진 상태이다.", "사라진 상태입니다."),
    ("여유 자금이 있다.", "있습니다."),
    ("별도 한도가 없다.", "없습니다."),
])
def test_converts_plain_to_polite(plain, polite):
    out = normalize_ending_style([{"text": plain, "title": "C"}], target="polite")
    assert out[0]["text"].endswith(polite), out[0]["text"]


def test_leaves_polite_untouched():
    text = "한도를 확인합니다. 기한을 지켜야 합니다."
    out = normalize_ending_style([{"text": text, "title": "C"}], target="polite")
    assert out[0]["text"] == text


def test_does_not_touch_questions():
    text = "정말 그럴까요? 확인해야 한다."
    out = normalize_ending_style([{"text": text, "title": "C"}], target="polite")
    assert "그럴까요?" in out[0]["text"]
    assert "확인해야 합니다." in out[0]["text"]


def test_preserves_numbers_and_terms():
    text = "10%, 최대 300만원의 추가 공제 특례가 사라진 상태이다."
    out = normalize_ending_style([{"text": text, "title": "C"}], target="polite")
    assert "10%" in out[0]["text"] and "300만원" in out[0]["text"]


def test_result_has_no_style_inconsistency():
    from auto_publisher.video_script import find_style_inconsistency
    chs = [
        {"text": "한도를 확인합니다. 기한을 지켜야 합니다. 서류를 냅니다. 금액을 셉니다.", "title": "A"},
        {"text": "유동성을 검토해야 한다. 무리하면 안 된다. 여유가 있다.", "title": "B"},
    ]
    out = normalize_ending_style(chs, target="polite")
    assert find_style_inconsistency(out) == []


def test_empty_safe():
    assert normalize_ending_style([], target="polite") == []
    assert normalize_ending_style([{"text": "", "title": "C"}], target="polite")[0]["text"] == ""


# ── ② 부가 산출물의 URL 누출 ─────────────────────────────────

def test_strips_url_params_from_nested_structures():
    from auto_publisher.video_script import strip_unspeakable_deep
    data = {
        "research_pack": {"sources": [
            {"name": "국세청", "url": "https://www.nts.go.kr/x.do?cntntsId=7875&mi=6449"},
        ]},
        "points": ["출처 https://a.b/c?d=1 참고", "세액공제 300만원"],
    }
    out = strip_unspeakable_deep(data)
    import json as _j
    dumped = _j.dumps(out, ensure_ascii=False)
    assert "cntntsId" not in dumped and "http" not in dumped
    assert "300만원" in dumped, "의미 있는 숫자는 남아야 한다"
    assert "국세청" in dumped, "출처 이름은 남아야 한다"


def test_deep_strip_keeps_structure():
    from auto_publisher.video_script import strip_unspeakable_deep
    data = {"a": [1, 2, {"b": "https://x.y"}], "c": None, "d": True}
    out = strip_unspeakable_deep(data)
    assert out["a"][0] == 1 and out["c"] is None and out["d"] is True
    assert out["a"][2]["b"] == ""


# ── ③ 고정 문장 틀 ───────────────────────────────────────────

def test_beat_wording_varies_by_topic():
    """주제어만 바뀌고 문장 틀이 같으면 매 대본이 같은 문장이 된다.

    비평 LLM 이 "'어떤 조건에서 결론이 갈리는지 잡힙니다', '블로그 글에서
    이어집니다' 등 부자연스러운 기계식 템플릿 문구" 라고 지적했다.
    """
    from auto_publisher.video_script import ensure_narrative_beats
    topics = ["ISA 만기 자금 이전", "해외 ETF 배당세", "적립식 투자 수익률", "연말정산 공제"]
    hooks = set()
    for t in topics:
        out = ensure_narrative_beats([{"text": "본문.", "title": "A"}, {"text": "끝.", "title": "B"}], topic=t)
        hooks.add(out[0]["text"].replace(t, "<T>"))
    assert len(hooks) >= 3, f"틀이 고정됨: {hooks}"


def test_beat_wording_is_deterministic():
    """같은 주제는 같은 문구여야 한다 — 캐시·재생성 비교가 성립해야 한다."""
    from auto_publisher.video_script import ensure_narrative_beats
    a = ensure_narrative_beats([{"text": "본문.", "title": "A"}], topic="ISA 만기")
    b = ensure_narrative_beats([{"text": "본문.", "title": "A"}], topic="ISA 만기")
    assert a[0]["text"] == b[0]["text"]
