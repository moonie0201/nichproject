"""대본이 낭독 가능한 형태인지 검증.

영상 대본은 사람이 소리 내어 읽는다. 화면에서 눈으로 훑는 글과 다르다.
실측(2026-09-04) 롱폼에서 이런 문장이 나왔다.

    "국세청 세법 가이드(콘텐츠 식별번호 7875, 메뉴 6449)에 따르면요, …" (133자)

출처 URL(https://www.nts.go.kr/...?cntntsId=7875&mi=6449)이 프롬프트에 통째로
실려서, LLM 이 쿼리 파라미터를 낭독 대본에 옮겨 적었다. 비평 LLM 이 "웹페이지
메뉴 식별번호를 음성 대본에서 직접 읽어 구두 전달이 부자연스럽다" 고 지적했다.
그리고 이 괄호 때문에 문장이 133자가 됐다 — 세 지적이 한 원인이었다.
"""
import pytest

from auto_publisher.video_script import strip_unspeakable


# ── URL·식별자 제거 ──────────────────────────────────────────

@pytest.mark.parametrize("text,gone", [
    ("자세한 내용은 https://www.nts.go.kr/nts/cm/cntnts/cntntsView.do?cntntsId=7875&mi=6449 에 있습니다.", "http"),
    ("출처는 www.nts.go.kr 입니다.", "www."),
    ("국세청 가이드(콘텐츠 식별번호 7875, 메뉴 6449)에 따르면 그렇습니다.", "식별번호"),
    ("자료(cntntsId=7875)를 보면 됩니다.", "cntntsId"),
])
def test_removes_unspeakable_tokens(text, gone):
    out = strip_unspeakable(text)
    assert gone not in out, out


def test_keeps_the_sentence_readable():
    """지우고 나서도 문장이 성립해야 한다 — 조각만 남기면 안 된다."""
    out = strip_unspeakable("국세청 가이드(콘텐츠 식별번호 7875, 메뉴 6449)에 따르면 60일 이내입니다.")
    assert "국세청 가이드" in out
    assert "60일 이내입니다" in out
    assert "()" not in out and "(  )" not in out
    assert "  " not in out, f"공백이 겹쳤다: {out}"


# ── 낭독해야 할 숫자는 지키다 ────────────────────────────────

@pytest.mark.parametrize("text", [
    "세액공제 한도는 300만원입니다.",
    "전환금액의 10퍼센트까지 적용됩니다.",
    "배당률은 3.25퍼센트입니다.",
    "만기일로부터 60일 이내에 옮겨야 합니다.",
    "2026년 기준으로 달라졌습니다.",
])
def test_keeps_meaningful_numbers(text):
    """식별번호만 지우고 금액·비율·기간은 남겨야 한다."""
    assert strip_unspeakable(text) == text


def test_blog_url_in_cta_is_removed_but_reference_stays():
    """CTA 의 블로그 주소도 읽을 수 없다. '블로그' 라는 말은 남긴다."""
    out = strip_unspeakable("전체 내용은 블로그 https://investiqs.net/ko/study/x/ 에서 확인하세요.")
    assert "http" not in out
    assert "블로그" in out


def test_empty_safe():
    assert strip_unspeakable("") == ""
    assert strip_unspeakable(None) == ""


# ── 챕터 전체에 적용 ─────────────────────────────────────────

def test_applied_across_chapters():
    from auto_publisher.video_script import strip_unspeakable_chapters
    chs = [
        {"start_sec": 0, "title": "A", "text": "출처 https://a.b/c?d=1 입니다.", "chart": None},
        {"start_sec": 60, "title": "B", "text": "정상 문장입니다.", "chart": None},
    ]
    out = strip_unspeakable_chapters(chs)
    assert "http" not in out[0]["text"]
    assert out[1]["text"] == "정상 문장입니다."


# ── 종결어미 일관성 ──────────────────────────────────────────
#
# 비평 지적: "정리와 CTA 챕터에서 종결어미 불일치('확인해야 한다' 평어체와
# '바랍니다' 경어체 혼용)". 방송 대본은 한 어투로 통일돼야 한다.
# 실측 분포에서 경어(습니다/합니다/됩니다/입니다) 45개 대 평어(한다/된다) 2개였다.
# 소수 쪽을 잡아내면 된다.

from auto_publisher.video_script import find_style_inconsistency


def test_detects_plain_style_among_polite():
    # 실측 분포가 경어 45 : 평어 2 였다. 소수가 명백한 실수일 때만 잡는다.
    text = ("한도를 확인합니다. 기한을 지켜야 합니다. 서류를 준비합니다. "
            "금액을 계산합니다. 계좌를 개설합니다. 이체를 신청합니다. "
            "증빙을 보관합니다. 신고를 마칩니다. "
            "만기일을 점검해야 한다.")
    hits = find_style_inconsistency([{"text": text, "title": "C"}])
    assert hits, "경어체 속 평어체를 잡아야 한다"
    assert "점검해야 한다" in hits[0]


def test_no_hit_when_consistent_polite():
    text = "한도를 확인합니다. 기한을 지켜야 합니다. 서류를 준비합니다."
    assert find_style_inconsistency([{"text": text, "title": "C"}]) == []


def test_no_hit_when_consistent_plain():
    text = "한도를 확인한다. 기한을 지켜야 한다. 서류를 준비한다."
    assert find_style_inconsistency([{"text": text, "title": "C"}]) == []


def test_question_and_exclamation_are_not_counted():
    """의문문·감탄은 어투 판정 대상이 아니다."""
    text = "한도를 확인합니다. 정말일까요? 기한을 지켜야 합니다. 서류를 준비합니다."
    assert find_style_inconsistency([{"text": text, "title": "C"}]) == []


def test_empty_safe():
    assert find_style_inconsistency([]) == []
    assert find_style_inconsistency([{"text": "", "title": "C"}]) == []
